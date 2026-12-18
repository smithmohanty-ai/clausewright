"""Review screen API (phase 2): job tree, document view, appended reviews, request guards."""

import http.client
import json
import sqlite3
import threading

import pytest

from clausewright.api import ApiError, document_view, job_tree, make_server, record_review
from clausewright.cli import main
from clausewright.ledger import Ledger


@pytest.fixture
def ledger_path(tmp_path, corpus):
    path = tmp_path / "ledger.db"
    main(["run", "--corpus", str(corpus), "--ledger", str(path)])
    return path


@pytest.fixture
def ledger(ledger_path):
    lg = Ledger(ledger_path)
    yield lg
    lg.db.close()


@pytest.fixture
def server(ledger_path, tmp_path):
    srv = make_server(ledger_path, tmp_path, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _req(srv, method, path, body=None, headers=None):
    port = srv.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    h = {"Host": f"127.0.0.1:{port}"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h |= {"Content-Type": "application/json", "X-Clausewright-Review": "1"}
    h |= headers or {}
    conn.request(method, path, body=data, headers=h)
    resp = conn.getresponse()
    out = resp.status, json.loads(resp.read() or b"null")
    conn.close()
    return out


def test_job_tree_lists_every_document_with_cost_and_subtasks(ledger):
    tree = job_tree(ledger, 1)
    assert tree["job"]["mode"] == "supervisor"
    assert len(tree["documents"]) == 10
    doc8 = next(d for d in tree["documents"] if d["doc_id"] == "doc-08")
    assert doc8["reread"] == 2
    assert [s["step"] for s in doc8["subtasks"]][:1] == ["gate"]
    assert all(s["cost_usd"] >= 0 for s in doc8["subtasks"])
    doc9 = next(d for d in tree["documents"] if d["doc_id"] == "doc-09")
    assert doc9["needs_review"] == ["liability_cap_usd"]


def test_every_field_points_at_a_clause_line_in_the_text(ledger, tmp_path):
    view = document_view(ledger, 1, "doc-03", tmp_path)
    by_clause = {ln["clause_id"]: ln for ln in view["lines"] if ln["clause_id"]}
    for f in view["fields"]:
        if f["clause_id"]:
            assert f["clause_id"] in by_clause, f["field"]
    pay = next(f for f in view["fields"] if f["field"] == "payment_terms_days")
    assert "within sixty days" in by_clause[pay["clause_id"]]["text"]


def test_doc_07_reread_shows_before_and_after(ledger, tmp_path):
    """DOC-07: a low-confidence field gets one targeted re-read, logged, with both values."""
    view = document_view(ledger, 1, "doc-06", tmp_path)
    f = next(f for f in view["fields"] if f["field"] == "payment_terms_days")
    assert f["status"] == "resolved_by_reread"
    assert (f["first_value"], f["value"]) == (60, 90)
    assert f["flag_reason"] == "amendment touches 4.2"
    assert f["reread"]["pass"] == "careful" and f["reread"]["target"] == "4.2"
    assert sum(1 for s in view["subtasks"] if s["step"] == "reread") == 1


def test_correction_is_appended_and_the_extraction_is_kept(ledger, tmp_path):
    before = document_view(ledger, 1, "doc-09", tmp_path)
    cap = next(f for f in before["fields"] if f["field"] == "liability_cap_usd")
    assert cap["status"] == "needs_review" and cap["value"] is None
    record_review(
        ledger, 1, "doc-09", "liability_cap_usd", {"action": "correct", "value": 1_000_000}
    )
    after = document_view(ledger, 1, "doc-09", tmp_path)
    cap = next(f for f in after["fields"] if f["field"] == "liability_cap_usd")
    assert cap["value"] is None, "the extracted value is never overwritten"
    assert cap["effective"]["value"] == 1_000_000
    assert cap["effective"]["decided_by"]["action"] == "correct"
    assert [json.loads(r["previous_json"]) for r in cap["reviews"]] == [None]
    assert job_tree(ledger, 1)["documents"][8]["needs_review"] == []


def test_reviews_cannot_be_edited_or_deleted(ledger, ledger_path):
    record_review(ledger, 1, "doc-01", "supplier", {"action": "accept"})
    db = sqlite3.connect(ledger_path)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE reviews SET value_json = '\"x\"'")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("DELETE FROM reviews")


@pytest.mark.parametrize(
    "body, message",
    [
        ({"action": "delete"}, "action"),
        ({"action": "correct"}, "needs a value"),
        ({"action": "correct", "value": {"nested": 1}}, "needs a value"),
        ({"action": "correct", "value": "x" * 201}, "needs a value"),
        ({"action": "accept", "note": 5}, "note"),
        (["accept"], "JSON object"),
    ],
)
def test_bad_reviews_are_refused(ledger, body, message):
    with pytest.raises(ApiError, match=message):
        record_review(ledger, 1, "doc-01", "supplier", body)


def test_unknown_field_or_document_is_a_404(ledger, tmp_path):
    with pytest.raises(ApiError) as e:
        record_review(ledger, 1, "doc-01", "not_a_field", {"action": "accept"})
    assert e.value.code == 404
    with pytest.raises(ApiError) as e:
        document_view(ledger, 1, "doc-99", tmp_path)
    assert e.value.code == 404


def test_http_round_trip(server):
    assert _req(server, "GET", "/api/jobs")[1][0]["job_id"] == 1
    status, body = _req(
        server,
        "POST",
        "/api/jobs/1/docs/doc-09/fields/liability_cap_usd/review",
        {"action": "correct", "value": 500000, "note": "lesser of $500,000 or fees"},
    )
    assert status == 200 and body["value"] == 500000
    status, view = _req(server, "GET", "/api/jobs/1/docs/doc-09")
    cap = next(f for f in view["fields"] if f["field"] == "liability_cap_usd")
    assert status == 200 and cap["effective"]["value"] == 500000


def test_post_needs_the_review_header(server):
    port = server.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request(
        "POST",
        "/api/jobs/1/docs/doc-01/fields/supplier/review",
        body=b'{"action":"accept"}',
        headers={"Host": f"127.0.0.1:{port}", "Content-Type": "application/json"},
    )
    assert conn.getresponse().status == 403


def test_another_origin_is_refused(server):
    status, body = _req(
        server,
        "POST",
        "/api/jobs/1/docs/doc-01/fields/supplier/review",
        {"action": "accept"},
        {"Origin": "http://evil.example"},
    )
    assert status == 403 and "origin" in body["error"]
    assert _req(server, "GET", "/api/jobs", headers={"Sec-Fetch-Site": "cross-site"})[0] == 403
    assert _req(server, "GET", "/api/jobs", headers={"Host": "evil.example"})[0] == 403


def test_path_tricks_do_not_match_a_route(server):
    assert _req(server, "GET", "/api/jobs/1/docs/..%2f..%2fetc")[0] == 404
    assert _req(server, "GET", "/api/jobs/1/docs/doc-01.txt")[0] == 404


def test_old_ledgers_get_the_new_columns(tmp_path):
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE fields (job_id INTEGER, doc_id TEXT, field TEXT, value_json TEXT,"
        " status TEXT, confidence REAL, clause_id TEXT, flag_reason TEXT)"
    )
    db.commit()
    db.close()
    lg = Ledger(path)
    cols = {r[1] for r in lg.db.execute("PRAGMA table_info(fields)")}
    lg.db.close()
    assert {"first_value_json", "first_confidence"} <= cols

"""Local API over the job ledger for the review screen.

Standard library only. Reads jobs, documents, subtasks and fields; the one write is a
reviewer decision (accept or correct a field), which is appended to the `reviews`
table. Extracted fields are never changed, so the ledger always shows what the
pipeline read and, separately, what a person decided.
"""

from __future__ import annotations

import json
import mimetypes
import re
import threading
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import NAME
from .acceptance import supported_by
from .ledger import Ledger
from .segment import clause_lines, segment

DEFAULT_PORT = 8771
REVIEW_HEADER = "X-Clausewright-Review"
MAX_BODY = 4096
_LOCK = threading.Lock()

_JOBS = re.compile(r"^/api/jobs$")
_JOB = re.compile(r"^/api/jobs/(\d+)$")
_DOC = re.compile(r"^/api/jobs/(\d+)/docs/(doc-\d{2,4})$")
_REVIEW = re.compile(r"^/api/jobs/(\d+)/docs/(doc-\d{2,4})/fields/([a-z_]{1,40})/review$")


class ApiError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def _row(r) -> dict[str, Any]:
    return dict(r) if r is not None else {}


def _effective(field: dict[str, Any], reviews: list[dict[str, Any]]) -> dict[str, Any]:
    """The value a downstream system should use: the latest review, else the extraction."""
    mine = [r for r in reviews if r["field"] == field["field"]]
    value = json.loads(field["value_json"]) if field["value_json"] else None
    if not mine:
        return {"value": value, "decided_by": None}
    last = mine[-1]
    return {
        "value": json.loads(last["value_json"]),
        "decided_by": {"action": last["action"], "reviewer": last["reviewer"], "at": last["at"]},
    }


def list_jobs(ledger: Ledger) -> list[dict[str, Any]]:
    return [{**_row(j), "reviews": len(ledger.reviews(j["job_id"]))} for j in ledger.jobs()]


def job_tree(ledger: Ledger, job_id: int) -> dict[str, Any]:
    job = ledger.job(job_id)
    if job is None:
        raise ApiError(404, f"job {job_id} not found")
    reviews = [_row(r) for r in ledger.reviews(job_id)]
    docs = []
    for d in ledger.documents(job_id):
        subs, fields = ledger.trail(job_id, d["doc_id"])
        decided = {r["field"] for r in reviews if r["doc_id"] == d["doc_id"]}
        open_review = [
            f["field"]
            for f in fields
            if f["status"] == "needs_review" and f["field"] not in decided
        ]
        docs.append(
            {
                **_row(d),
                "flagged": sum(1 for f in fields if f["flag_reason"]),
                "reread": sum(1 for f in fields if f["first_confidence"] is not None),
                "needs_review": open_review,
                "reviewed": sorted(decided),
                "subtasks": [_row(s) for s in subs],
            }
        )
    return {"product": NAME, "job": _row(job), "documents": docs, "reviews": len(reviews)}


def _doc_path(corpus: Path, doc_id: str, suffix: str) -> Path:
    base = corpus.resolve()
    path = (base / f"{doc_id}{suffix}").resolve()
    if not path.is_relative_to(base):
        raise ApiError(400, "bad document id")
    return path


def document_view(ledger: Ledger, job_id: int, doc_id: str, root: Path) -> dict[str, Any]:
    job = ledger.job(job_id)
    if job is None:
        raise ApiError(404, f"job {job_id} not found")
    doc = next((d for d in ledger.documents(job_id) if d["doc_id"] == doc_id), None)
    if doc is None:
        raise ApiError(404, f"{doc_id} is not in job {job_id}")
    corpus = root / job["corpus"]
    text_path = _doc_path(corpus, doc_id, ".txt")
    text = text_path.read_text(encoding="utf-8") if text_path.exists() else ""
    label_path = _doc_path(corpus, doc_id, ".label.json")
    label = json.loads(label_path.read_text()) if label_path.exists() else None

    parsed = segment(doc_id, text)
    by_line = clause_lines(parsed)
    lines = [
        {
            "n": i,
            "text": ln,
            "section": by_line.get(i, (None, None))[0],
            "clause_id": by_line.get(i, (None, None))[1],
        }
        for i, ln in enumerate(text.splitlines())
    ]
    subs, fields = ledger.trail(job_id, doc_id)
    reviews = [_row(r) for r in ledger.reviews(job_id, doc_id)]
    rereads = {}
    for s in subs:
        if s["step"] == "reread" and s["detail"]:
            rereads[s["detail"].split(":", 1)[0]] = _row(s)
    out_fields = []
    for f in fields:
        f = _row(f)
        out_fields.append(
            {
                "field": f["field"],
                "value": json.loads(f["value_json"]) if f["value_json"] else None,
                "status": f["status"],
                "confidence": f["confidence"],
                "clause_id": f["clause_id"],
                "flag_reason": f["flag_reason"],
                "first_value": json.loads(f["first_value_json"]) if f["first_value_json"] else None,
                "first_confidence": f["first_confidence"],
                "reread": rereads.get(f["field"]),
                "expected": (label or {}).get("fields", {}).get(f["field"]),
                "has_label": label is not None and f["field"] in label.get("fields", {}),
                "reviews": [r for r in reviews if r["field"] == f["field"]],
                **{"effective": _effective(f, reviews)},
            }
        )
    return {
        "job": _row(job),
        "document": _row(doc),
        "title": parsed.title,
        "lines": lines,
        "fields": out_fields,
        "subtasks": [_row(s) for s in subs],
        "trap": (label or {}).get("trap"),
    }


def _scalar(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool)) and len(str(value)) <= 200


MIN_OVERRIDE_NOTE = 10


def record_review(
    ledger: Ledger, job_id: int, doc_id: str, field: str, body: Any, root: Path
) -> dict[str, Any]:
    """Accept or correct a field. A correction must be a value the contract states, like
    any reader's answer; a reviewer who knows better can override, with a note."""
    if not isinstance(body, dict):
        raise ApiError(400, "body must be a JSON object")
    action = body.get("action")
    if action not in ("accept", "correct"):
        raise ApiError(400, "action must be 'accept' or 'correct'")
    reviewer = body.get("reviewer") or "reviewer"
    note = body.get("note")
    if not isinstance(reviewer, str) or len(reviewer) > 80:
        raise ApiError(400, "reviewer must be a short string")
    if note is not None and (not isinstance(note, str) or len(note) > 500):
        raise ApiError(400, "note must be a string of at most 500 characters")
    _, fields = ledger.trail(job_id, doc_id)
    row = next((f for f in fields if f["field"] == field), None)
    if row is None:
        raise ApiError(404, f"{field} is not a field of {doc_id} in job {job_id}")
    current = _effective(_row(row), [_row(r) for r in ledger.reviews(job_id, doc_id)])["value"]
    if action == "correct":
        if "value" not in body or not _scalar(body["value"]):
            raise ApiError(400, "a correction needs a value: text, number, true/false or null")
        value = body["value"]
        if value == current:
            raise ApiError(400, "the correction is the same as the current value; accept it")
        override = body.get("override") is True
        if override and (not note or len(note.strip()) < MIN_OVERRIDE_NOTE):
            raise ApiError(400, "an override needs a note saying where the value comes from")
        if not override:
            text = _contract_text(ledger, root, job_id, doc_id)
            if not supported_by(field, value, text):
                raise ApiError(
                    422,
                    f"{value!r} is not stated in the contract; check it, or override with a note",
                )
    else:
        value, override = current, False
    review_id = ledger.add_review(
        job_id,
        doc_id,
        field,
        action,
        value,
        current,
        reviewer,
        note,
        datetime.now(UTC).isoformat(timespec="seconds"),
        override=override,
    )
    return {
        "review_id": review_id,
        "field": field,
        "action": action,
        "value": value,
        "override": override,
    }


def _contract_text(ledger: Ledger, root: Path, job_id: int, doc_id: str) -> str:
    job = ledger.job(job_id)
    path = _doc_path(root / job["corpus"], doc_id, ".txt") if job else None
    return path.read_text(encoding="utf-8") if path and path.exists() else ""


def make_handler(ledger_path: Path, root: Path, static_dir: Path | None):
    class Handler(BaseHTTPRequestHandler):
        server_version = "clausewright"

        def log_message(self, format, *args):  # noqa: A002  keep the terminal quiet for demos
            return

        def _json(self, code: int, body: Any) -> None:
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def _local_only(self) -> bool:
            """Refuse requests not addressed to this server (DNS rebinding) or sent by a
            page on another site (cross-site reads and writes)."""
            port = self.server.server_address[1]
            allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
            if self.headers.get("Host", "") not in allowed:
                self._json(403, {"error": "host not allowed"})
                return False
            origin = self.headers.get("Origin")
            if origin is not None and origin.removeprefix("http://") not in allowed:
                self._json(403, {"error": "origin not allowed"})
                return False
            if self.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
                self._json(403, {"error": "cross-site request refused"})
                return False
            return True

        def _with_ledger(self, fn):
            with _LOCK:
                ledger = Ledger(ledger_path)
                try:
                    return self._json(200, fn(ledger))
                except ApiError as exc:
                    return self._json(exc.code, {"error": str(exc)})
                finally:
                    ledger.db.close()

        def do_GET(self):
            if not self._local_only():
                return None
            path = self.path.split("?", 1)[0]
            if _JOBS.match(path):
                return self._with_ledger(list_jobs)
            if m := _JOB.match(path):
                return self._with_ledger(lambda lg: job_tree(lg, int(m.group(1))))
            if m := _DOC.match(path):
                return self._with_ledger(
                    lambda lg: document_view(lg, int(m.group(1)), m.group(2), root)
                )
            if path.startswith("/api/"):
                return self._json(404, {"error": "not found"})
            return self._static(path)

        def do_POST(self):
            if not self._local_only():
                return None
            if self.headers.get(REVIEW_HEADER) != "1":
                return self._json(403, {"error": f"{REVIEW_HEADER} header required"})
            ctype = self.headers.get("Content-Type", "").split(";")[0].strip()
            if ctype != "application/json":
                return self._json(415, {"error": "Content-Type must be application/json"})
            m = _REVIEW.match(self.path)
            if not m:
                return self._json(404, {"error": "not found"})
            try:
                length = int(self.headers.get("Content-Length", "0") or 0)
            except ValueError:
                return self._json(400, {"error": "bad Content-Length"})
            if length <= 0 or length > MAX_BODY:
                return self._json(413, {"error": f"body must be 1 to {MAX_BODY} bytes"})
            try:
                body = json.loads(self.rfile.read(length))
            except ValueError:
                return self._json(400, {"error": "body is not JSON"})
            job, doc, field = int(m.group(1)), m.group(2), m.group(3)
            return self._with_ledger(lambda lg: record_review(lg, job, doc, field, body, root))

        def _static(self, path: str):
            if static_dir is None:
                return self._json(404, {"error": "review screen not built: run pnpm build in ui/"})
            rel = "index.html" if path in ("", "/") else path.lstrip("/")
            target = (static_dir / rel).resolve()
            if not target.is_relative_to(static_dir.resolve()) or not target.is_file():
                return self._json(404, {"error": "not found"})
            data = target.read_bytes()
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

    return Handler


def default_static_dir() -> Path | None:
    built = Path(__file__).resolve().parents[2] / "ui" / "dist"
    return built if (built / "index.html").exists() else None


def make_server(
    ledger_path: Path,
    root: Path | None = None,
    port: int = DEFAULT_PORT,
    static_dir: Path | None = None,
):
    handler = make_handler(ledger_path, root or Path.cwd(), static_dir)
    return ThreadingHTTPServer(("127.0.0.1", port), handler)


def serve(ledger_path: Path, port: int = DEFAULT_PORT) -> None:
    static_dir = default_static_dir()
    server = make_server(ledger_path, Path.cwd(), port, static_dir)
    print(f"{NAME} review screen on http://127.0.0.1:{port}/ (Ctrl+C to stop)")
    if static_dir is None:
        print("   ui/dist not found: build it with `cd ui && pnpm install && pnpm build`")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

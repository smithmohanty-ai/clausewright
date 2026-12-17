import sqlite3

from conftest import ROOT

from clausewright.cli import main


def test_run_writes_ledger(corpus, tmp_path, capsys):
    ledger = tmp_path / "ledger.db"
    rates = str(ROOT / "config" / "rates.json")
    main(["run", "--corpus", str(corpus), "--ledger", str(ledger), "--rates", rates])
    out = capsys.readouterr().out
    assert "field accuracy 79/80" in out and "escaped errors 0" in out
    db = sqlite3.connect(ledger)
    assert db.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 10
    assert db.execute("SELECT COUNT(*) FROM fields").fetchone()[0] == 80
    assert db.execute("SELECT COUNT(*) FROM subtasks WHERE step='reread'").fetchone()[0] == 8


def test_show_prints_trail(corpus, tmp_path, capsys):
    ledger = tmp_path / "ledger.db"
    args = ["--corpus", str(corpus), "--ledger", str(ledger)]
    main(["run", *args])
    capsys.readouterr()
    main(["show", "doc-05", *args])
    out = capsys.readouterr().out
    assert "followed PRICING AND FEES" in out
    assert "resolved_by_reread" in out

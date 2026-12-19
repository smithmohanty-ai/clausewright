"""pull key terms out of supply agreements, with a ledger of every step."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from . import NAME
from .evaluate import Score, load_label, score
from .generate import FIELDS, generate
from .ledger import Ledger
from .pipeline import Meter, Supervisor, load_manifests, load_rates, run_baseline

DEFAULT_CORPUS = Path("corpus")
DEFAULT_LEDGER = Path(".clausewright/ledger.db")
DEFAULT_RATES = Path("config/rates.json")


def _docs(corpus: Path) -> list[Path]:
    docs = sorted(corpus.glob("doc-*.txt"))
    if not docs:
        sys.exit(f"no documents in {corpus}; run `clausewright generate` first")
    return docs


def _chain(reader: str):
    """The re-read chain: a hosted reader first if asked for, the local reader always last."""
    from .readers import CAREFUL

    if reader != "hosted":
        return [("local", CAREFUL)]
    from .hosted import HostedReader, ReaderConfig, ReaderConfigError

    try:
        hosted = HostedReader(ReaderConfig.from_env())
    except ReaderConfigError as exc:
        sys.exit(str(exc))
    return [("hosted", hosted.careful()), ("local", CAREFUL)]


def _run(
    mode: str,
    corpus: Path,
    ledger_path: Path,
    rates: Path,
    max_rereads=None,
    reader: str = "local",
    reread_timeout_s: float | None = None,
):
    meter = Meter(load_rates(rates))
    ledger = Ledger(ledger_path)
    job = ledger.start_job(mode, str(corpus), datetime.now(UTC).isoformat(timespec="seconds"))
    supervisor = Supervisor(
        load_manifests(),
        meter,
        max_rereads=max_rereads,
        careful=_chain(reader),
        reread_timeout_s=reread_timeout_s,
    )
    rows = []
    for path in _docs(corpus):
        text = path.read_text(encoding="utf-8")
        doc_id = path.stem
        result = (
            run_baseline(doc_id, text, meter)
            if mode == "baseline"
            else supervisor.run(doc_id, text)
        )
        for step in result.steps:
            ledger.subtask(job, doc_id, **step)
        for name, fr in result.fields.items():
            ledger.field(job, doc_id, name, fr)
        ledger.document(
            job,
            doc_id,
            doc_type="supply_agreement" if result.status != "rejected" else None,
            status=result.status,
            tokens_in=result.tokens_in,
            tokens_out=result.tokens_out,
            cost_usd=result.cost_usd,
            ms=result.ms,
        )
        rows.append((result, score(result, load_label(path))))
    return job, rows


def _print_run(job: int, mode: str, rows) -> Score:
    total = Score()
    cost = ms = 0.0
    print(f"job {job} · {mode} · {len(rows)} documents\n")
    print(
        f"{'doc':<8}{'correct':>9}{'flagged':>9}{'re-read':>9}{'review':>8}{'escaped':>9}"
        f"{'tokens':>8}{'est. $':>10}{'ms':>8}"
    )
    for result, s in rows:
        total.add(s)
        cost += result.cost_usd
        ms += result.ms
        print(
            f"{result.doc_id:<8}{s.correct:>6}/{s.total:<2}{s.flagged:>9}{s.rereads:>9}"
            f"{s.review:>8}{s.escaped:>9}{result.tokens_in + result.tokens_out:>8}"
            f"{result.cost_usd:>10.5f}{result.ms:>8.2f}"
        )
    n = len(rows)
    print(
        f"\nfield accuracy {total.correct}/{total.total} ({total.accuracy:.1%}) · "
        f"flagged {total.flagged} · resolved by re-read {total.rereads} · "
        f"sent to review {total.review} · escaped errors {total.escaped}"
    )
    print(f"est. cost ${cost / n:.5f} per document · {ms / n:.2f} ms per document")
    for w in total.wrong_fields:
        print(f"  escaped: {w}")
    return total


def cmd_generate(args) -> None:
    written = generate(args.out, seed=args.seed, count=args.count)
    print(f"wrote {len(written)} agreements and labels to {args.out}/ (seed {args.seed})")


def cmd_run(args) -> None:
    mode = "baseline" if args.baseline else "supervisor"
    max_rereads = 0 if args.no_reread else None
    if args.no_reread:
        mode = "supervisor-no-reread"
    if args.reader == "hosted":
        mode += "-hosted"
    job, rows = _run(
        mode,
        args.corpus,
        args.ledger,
        args.rates,
        max_rereads,
        reader=args.reader,
        reread_timeout_s=args.reread_timeout,
    )
    _print_run(job, mode, rows)


def cmd_compare(args) -> None:
    results = {}
    for mode, kw in [
        ("baseline", {}),
        ("supervisor-no-reread", {"max_rereads": 0}),
        ("supervisor", {}),
    ] + (
        [("supervisor-hosted", {"reader": "hosted", "reread_timeout_s": args.reread_timeout})]
        if args.reader == "hosted"
        else []
    ):
        job, rows = _run(mode, args.corpus, args.ledger, args.rates, **kw)
        s = Score()
        for _, sc in rows:
            s.add(sc)
        cost = sum(r.cost_usd for r, _ in rows) / len(rows)
        tokens = sum(r.tokens_in + r.tokens_out for r, _ in rows) / len(rows)
        results[mode] = (s, cost, tokens, job)
    print(
        f"{'design':<24}{'accuracy':>10}{'review':>8}{'escaped':>9}{'tokens/doc':>12}"
        f"{'est. $/doc':>12}"
    )
    for mode, (s, cost, tokens, _) in results.items():
        print(
            f"{mode:<24}{s.accuracy:>10.1%}{s.review:>8}{s.escaped:>9}{tokens:>12.0f}{cost:>12.5f}"
        )
    print("\nbaseline: same fast reader over the whole document, one pass, no routing or flags.")


def cmd_show(args) -> None:
    ledger = Ledger(args.ledger)
    job = args.job or ledger.latest_job("supervisor")
    if job is None:
        sys.exit("no supervisor run in the ledger yet; run `clausewright run` first")
    subs, fields = ledger.trail(job, args.doc_id)
    if not subs:
        sys.exit(f"{args.doc_id} is not in job {job}")
    print(f"{args.doc_id} · job {job}\n\nsteps")
    for s in subs:
        who = f"{s['specialist']} " if s["specialist"] else ""
        print(
            f"  {s['step']:<8}{who}[{s['pass']}] {s['target']}: {s['detail'] or ''}"
            f"  ({s['tokens_in']}+{s['tokens_out']} tokens)"
        )
    print("\nfields")
    for f in fields:
        value = json.loads(f["value_json"])
        flag = f"  <- {f['flag_reason']}" if f["flag_reason"] else ""
        print(f"  {f['field']:<22}{value!s:<30}{f['status']:<20}{f['clause_id'] or '':<6}{flag}")
    reviews = ledger.reviews(job, args.doc_id)
    if reviews:
        print("\nreviews (appended; the fields above are unchanged)")
        for r in reviews:
            note = f"  ({r['note']})" if r["note"] else ""
            print(
                f"  #{r['review_id']} {r['field']:<22}{r['action']:<8}"
                f"{json.loads(r['previous_json'])!s} -> {json.loads(r['value_json'])!s}"
                f"  by {r['reviewer']} at {r['at']}{note}"
            )


def cmd_serve(args) -> None:
    from .api import serve

    serve(args.ledger, port=args.port)


def cmd_console(args) -> None:
    from .console import main as console_main

    console_main(port=args.port, open_browser=not args.no_open)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="clausewright", description=f"{NAME}: {__doc__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="write synthetic agreements with labels")
    g.add_argument("--out", type=Path, default=DEFAULT_CORPUS)
    g.add_argument("--seed", type=int, default=7)
    g.add_argument("--count", type=int, default=25)
    g.set_defaults(fn=cmd_generate)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    common.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    common.add_argument("--rates", type=Path, default=DEFAULT_RATES)
    common.add_argument(
        "--reader",
        choices=["local", "hosted"],
        default="local",
        help="careful reader for re-reads; hosted falls back to local (CLAUSEWRIGHT_READER_*)",
    )
    common.add_argument(
        "--reread-timeout", type=float, default=None, help="seconds before a re-read falls back"
    )

    r = sub.add_parser("run", parents=[common], help="extract terms and score against labels")
    r.add_argument("--baseline", action="store_true", help="single pass over the whole document")
    r.add_argument("--no-reread", action="store_true", help="send every flag straight to review")
    r.set_defaults(fn=cmd_run)

    c = sub.add_parser("compare", parents=[common], help="baseline against the supervisor")
    c.set_defaults(fn=cmd_compare)

    s = sub.add_parser("show", parents=[common], help="the ledger trail for one document")
    s.add_argument("doc_id")
    s.add_argument("--job", type=int)
    s.set_defaults(fn=cmd_show)

    sv = sub.add_parser("serve", parents=[common], help="review screen on 127.0.0.1")
    sv.add_argument("--port", type=int, default=8771)
    sv.set_defaults(fn=cmd_serve)

    sub.add_parser("fields", help="list the fields extracted").set_defaults(
        fn=lambda a: print("\n".join(FIELDS))
    )

    k = sub.add_parser("console", help="local page to run tests, record a run, capture images")
    k.add_argument("--port", type=int, default=8765)
    k.add_argument("--no-open", action="store_true", help="do not open a browser")
    k.set_defaults(fn=cmd_console)

    args = parser.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()

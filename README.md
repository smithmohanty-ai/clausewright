# Clausewright

Pull the terms finance tracks out of supply agreements, and say which ones a person should check.

A procurement team with a few hundred supplier agreements needs the same eight facts from each: who the supplier is, when it started, how long it runs, whether it renews on its own, how much notice stops that, how fast invoices are paid, what liability is capped at, and which state's law governs. The facts are easy to read in a clean contract. They hide in real ones: a number written only in words, a term in years, a cap that points at another section, an amendment at the back that changes clause 4.2.

Clausewright reads each agreement with a fixed supervisor and two narrow specialists. Anything a specialist is unsure of gets one targeted re-read of the exact clause. Anything still unsure goes to a person. Every step lands in a SQLite job ledger with its tokens, cost and time.

Phase 1 is a CLI over ten synthetic agreements. Every company and figure is invented; Fernhill Supply Co. is always the buyer.

## Results (seed 7, ten agreements, 80 fields)

| Design | Field accuracy | Sent to review | Escaped errors | Tokens per doc | Est. cost per doc |
| --- | ---: | ---: | ---: | ---: | ---: |
| Single pass over the whole document | 81.2% | 0 | 15 | 813 | $0.00484 |
| Supervisor, flags go straight to review | 90.0% | 8 | 0 | 808 | $0.00482 |
| Supervisor with one targeted re-read | **98.8%** | **1** | **0** | 987 | $0.00560 |

An escaped error is a wrong value that went through with no flag. That is the number that matters: a wrong payment term that nobody looks at costs more than a field a person confirms in ten seconds. The baseline uses the same fast reader as the supervisor, so the gap comes from routing, flags and re-reads, not a better reader. The one field sent to review is a liability cap written as "the greater of $750,000 and the Annual Fees", which by design always goes to a person (DR-002).

Cost is an estimate at the reference rate in `config/rates.json` (tokens = characters / 4), so routing choices show up as cost before a hosted reader is plugged in. The re-reads add about 16% tokens and remove every escaped error.

## Run it

```sh
uv sync
uv run clausewright generate          # ten agreements and labels in corpus/ (already committed)
uv run clausewright run               # extract, flag, re-read, score against labels
uv run clausewright compare           # baseline against the supervisor
uv run clausewright show doc-05       # the ledger trail for one agreement
```

`scripts/demo.sh` runs the 60-second demo, pausing before each step.

## Review screen

A per-document screen over the job ledger. The contract is on the left with every clause numbered; the extracted fields are on the right, each tied to its source clause. Click a field and its clause lights up. The flags panel lists every low-confidence field with its reason, and for re-read fields the fast-pass value and confidence beside the re-read value. A reviewer can accept or correct any field: the decision is appended to a `reviews` table (SQLite triggers refuse updates and deletes) and the extracted value is never overwritten. The Job tree tab shows job, documents and subtasks with status, tokens, estimated cost and time.

```sh
uv run clausewright run                        # a job to review
cd ui && pnpm install && pnpm build && cd ..   # once
uv run clausewright serve                      # http://127.0.0.1:8771/
uv run clausewright show doc-09                # trail now ends with the appended reviews
```

The API binds 127.0.0.1, refuses other Host headers, other origins and cross-site requests, and accepts a review only as JSON with an `X-Clausewright-Review` header.

![Correcting the formula cap](docs/img/review-correction.png)
![Re-read with before and after values](docs/img/review-reread.png)
![Job tree](docs/img/review-job-tree.png)

## Test console

A local page with three tabs, for checking the build and keeping evidence of a run:

```sh
uv run clausewright console                                    # opens http://127.0.0.1:8765/
uv run --group shots python scripts/capture_screenshots.py   # refresh the PNGs below
```

| Tab     | What it does                                                                                                                                                  |
| ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Tests   | Runs the pytest suite and shows every case by file with status, time and failure detail. **Run eval** runs the baseline comparison and shows it as a table. Earlier runs stay selectable.                              |
| Record  | Runs the demo steps in a scratch folder (the checkout is never touched) and keeps each step's command, output, exit code, timing and changed files. Step through a recording or play it back. |
| Images  | Lists the PNGs in `docs/img` and recaptures the three tabs with a headless browser, so the screenshots here match the current build.                          |

A Playwright browser test drives the same page end to end (runs the suite, records a run and plays it back, opens the images) and saves a video of the session to `.clausewright/console/videos/`:

```sh
BROWSER_TESTS=1 uv run --group shots pytest tests/browser -v
```

CI runs it in a separate `browser` job and keeps the video as a build artifact.

Results and recordings are kept in `.clausewright/console/`, which git ignores. The server listens on 127.0.0.1 only and runs a fixed set of commands; it takes no command text from the page. Screenshots use the installed Chrome, or Playwright's Chromium after `uv run --group shots playwright install chromium`.

| Tests | Record |
| ----- | ------ |
| ![Tests tab](docs/img/console-tests.png) | ![Record tab](docs/img/console-record.png) |

## How it works

User journey, flows, state and architecture diagrams, with a storyboard: [docs/diagrams](docs/diagrams/README.md).

```
agreement ──► gate ──► segment ──► route ──────────────► fast read ──► flag? ──► careful re-read ──► accepted
              (type)   (sections,   parties-and-term                    │          (one, of the       │
                        clauses,    commercial-terms                    │           exact clause)     └► review
                        amendments)   (manifests)                       └──────────────────────────────► accepted
                                                       every step ──► job ledger (SQLite)
```

1. **Gate.** Only supply agreements go on. Anything else is rejected before extraction.
2. **Segment.** Split into sections and numbered clauses; parse every amendment into (clause, old text, new text).
3. **Route.** Each specialist is a JSON manifest (`src/clausewright/manifests/`) that maps each field to the one section it lives in. Specialists get section pointers, never the whole document.
4. **Flag.** A field is flagged when its reader is under the manifest's confidence threshold, or when an amendment touches the clause its value came from.
5. **Re-read.** Each flagged field gets one re-read of its clause, with amendments applied and cross-references followed (a cap that says "the Annual Fees" pulls in the Pricing section, and only that). Still unsure, it goes to review. No loops.
6. **Ledger.** `jobs`, `documents`, `subtasks` and `fields` tables record every step, the clause each value came from and why anything was flagged.

The readers in phase 1 are deterministic, so the demo and CI run offline with no keys. A hosted reader implements the same interface (`readers.py`) in phase 3.

## Failure modes covered

| Trap in the agreement | What happens |
| --- | --- |
| Payment days written only in words ("forty-five days") | Fast reader flags it; re-read parses the words |
| Initial term in years | Read as months |
| No automatic renewal | Renewal false, notice period empty, no flag |
| Liability cap points at the Annual Fees | Flagged; re-read follows the pointer to Pricing |
| Amendment changes clause 4.2 or 2.2 | Flagged because the clause is amended; re-read applies the amendment |
| Notice period written only in words | Flagged; re-read parses the words |
| Cap is "the greater of" a floor and fees | Always sent to review |
| Effective date written longhand ("the 3rd day of June, 2026") | Flagged; re-read parses it |
| A definition with its own "within twenty (20) days" before the payment clause | Routing keeps it away from the payment field; the whole-document baseline reads it as the payment term |
| A document that is not a supply agreement | Rejected at the gate |

Evals and the case for each trap: `docs/evals.md`. Decisions: `docs/decisions/`.

## Not built yet

More document types, real files and OCR, a hosted reader, 25 or more labelled agreements and a small against large reader comparison (phase 3).

## License

Apache-2.0

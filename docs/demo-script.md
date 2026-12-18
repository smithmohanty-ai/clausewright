# Phase 1 demo: recording script (about 60 seconds)

Setup: terminal at 120 columns, font 16 pt or larger, dark theme, repo root. Run `uv sync` once before recording so nothing downloads on camera. Start the recording, then run `scripts/demo.sh`; it pauses before each step, so press Enter when you finish each line of narration.

| Time | On screen | Say |
| ---- | --------- | --- |
| 0:00 | README title | "Procurement needs the same eight terms from every supplier agreement. This pulls them out and says which ones a person should check. This is Clausewright." |
| 0:06 | Clause 4.2 and the amendment | "Here is why it is hard. Clause 4.2 says sixty days. An amendment at the back changes it to ninety." |
| 0:13 | `run` table | "Ten synthetic agreements, eighty fields. A supervisor routes each section to one of two specialists. Eight fields come back unsure and get one targeted re-read. Seventy-nine correct, one sent to review, zero wrong values let through." |
| 0:28 | `show doc-06` | "The ledger shows why: payment terms were flagged because an amendment touches 4.2, re-read with the amendment applied, ninety days." |
| 0:38 | `show doc-09` | "This cap is the greater of a floor and the annual fees. That depends on fees at claim time, so it always goes to a person." |
| 0:46 | `compare` | "Against a single pass with the same reader: eighty-one percent and fifteen wrong values through. The re-reads cost sixteen percent more tokens and remove every escaped error." |
| 0:57 | Back to README | "Narrow specialists, one re-read, then a person. Next: a review screen per document." |

## After recording

- Trim to about 60 seconds; keep the totals line of `run` and the `compare` table on screen for at least 2 seconds each.
- Upload the video as an asset on a GitHub release (for example `v0.0.1-demo`), or drag it into the README editor on GitHub. Video files are in `.gitignore` and stay out of git history.

# Phase 2 demo: review screen (about 60 seconds)

Setup: browser at 125% zoom, 1440 wide. `rm -rf .clausewright && uv run clausewright run`, build the page once (`pnpm -C ui install && pnpm -C ui build`), `uv run clausewright serve`, open http://127.0.0.1:8771/.

| Time | On screen | Say |
| ---- | --------- | --- |
| 0:00 | doc-09 open, contract left, fields right | "Twenty-five supply agreements went through the pipeline. Six fields across them need a person; nothing wrong went through unflagged." |
| 0:08 | Click `payment_terms_days` | "Every field points at the clause it came from. Click it, the clause lights up." |
| 0:15 | Open doc-06, flags panel | "Here an amendment changed the payment clause. The fast pass read 60; the targeted re-read applied the amendment and read 90. Both are kept." |
| 0:27 | Back to doc-09, `liability_cap_usd` | "This cap is a formula, so the pipeline refused to guess and sent it to review." |
| 0:35 | Correct, type the value and a note, Save | "The reviewer corrects it. That is a new ledger event; the extraction is never overwritten." |
| 0:45 | History line under the field | "Who, when, from what, to what, and why." |
| 0:50 | Job tree tab | "And the whole job: every document, every subtask, tokens and cost." |

# Phase 3 demo: what scanning and pagination do to contracts (about 90 seconds)

Setup: `uv run clausewright compare`, then `uv run clausewright serve`.

| Time | On screen | Say |
| ---- | --------- | --- |
| 0:00 | Compare table | "Twenty-five agreements. The single pass lets 37 wrong values through. The supervisor lets none through and sends 6 fields to a person." |
| 0:12 | doc-13, `liability_cap_usd` | "This page was scanned. OCR turned $500,000 into $SOO,OOO. The re-read can repair the figure, but nothing in the clause confirms it in words, so a person checks it." |
| 0:28 | doc-13, `payment_terms_days` | "Same page, but here the words say sixty, so the repaired figure is confirmed and accepted." |
| 0:40 | doc-14, `payment_terms_days` | "Words say thirty, figure says 60. The single pass read 60. We send it to a person." |
| 0:52 | doc-15 | "This page was rotated with no text layer. The two fields on it go to review with the page named. No re-read is spent on empty text." |
| 1:05 | `uv run pytest -q -k "timeout or invented"` | "If the hosted reader times out, the local reader answers. If a reader invents a number the contract never states, it is not accepted." |
| 1:20 | README hosted reader section | "Live numbers for a small against a large reader are the next step; the harness is ready." |

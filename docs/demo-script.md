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

# DR-004: One acceptance policy, applied to readers and reviewers alike

Status: accepted · Date: 2026-12-19

## Context

The checks that decide whether a value may stand (grounding, OCR repair, words-vs-figure, amendments) were small pure functions, but the decision lived in how three call sites chained them, and each call site fed them different text. That is how grounding came to check the whole contract instead of the field's clause: a figure stated anywhere in the agreement passed. Reviewer corrections were not checked at all.

## Decision

1. `acceptance.py` owns the order of the checks and the text each one sees. The fast pass asks `fast_flag`, the re-read asks `reread_view` and `reread_verdict`. Flags carry a kind, not just a sentence, so no step matches on another step's wording.
2. A value is grounded in its own section (fast pass) or in its clause plus any section the re-read cited, never in the whole contract.
3. A words-vs-figure conflict always goes to a person, however confident the re-read is: no reader can tell which number the parties meant.
4. A reviewer's correction must be a value the contract states. A reviewer who read it elsewhere (a signed paper copy, a page with no text) ticks override and must write a note of at least ten characters; the override is recorded in the append-only `reviews` table.

## Consequences

- Policy changes happen in one module, tested on single clauses (`tests/test_acceptance.py`) rather than whole corpus documents.
- Scores on the 25-contract corpus are unchanged: 97.0% field accuracy, 6 to review, 0 escaped.
- Reviewers cannot type a plausible number by mistake and have it count as reviewed; they can still record a value the text does not show, with the reason on record.
- The hosted reader keeps its own evidence checks (the quote must be in the clause and state the value); those judge the reader's evidence, not the field.

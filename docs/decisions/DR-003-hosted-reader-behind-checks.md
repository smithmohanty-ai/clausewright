# DR-003: A hosted reader sits behind the same checks and in front of a local fallback

Status: accepted · Date: 2026-12-18

## Context

The local careful reader is a set of rules. It is exact on the traps it knows and blind to new phrasing. A hosted model reads new phrasing well but can return a value the agreement never states, can time out, and costs a call per field. Scanned pages add a third problem: the text itself is wrong (`$SOO,OOO`), so any reader, local or hosted, can be confidently wrong.

## Decision

1. **Same interface.** The hosted reader implements the careful-reader interface: one clause in, one Reading out. It never sees the whole agreement.
2. **Evidence or nothing.** It must copy its evidence from the clause. Evidence not found in the clause means no value.
3. **The supervisor checks every answer, whoever gave it.** A value must be grounded in the full text (digits, words or the dollar amount); words and figures in the clause must agree; a figure on an OCR page is accepted only when words in the same clause confirm it. Any failure sends the field to review.
4. **Fallback chain.** Hosted first, local second, each under a timeout. If every reader fails, the field goes to review with the failure named in the flag. A reader outage never becomes a value.
5. **Configured from the environment only.** Endpoint, model and key are never in the repo.

## Consequences

- A better reader can only move fields from review to accepted on cases the checks already allow; it cannot add escaped errors without a test failing.
- Some fields will always reach a person (formula caps, word and figure conflicts, OCR figures without words). That is the design, not a reader limit.
- The small against large comparison measures review rate, cost and latency at a fixed escaped-error count of zero, which is the trade a buyer actually makes.

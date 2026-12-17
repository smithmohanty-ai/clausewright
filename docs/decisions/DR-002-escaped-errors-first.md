# DR-002: Escaped errors are the headline metric, and formula caps always go to a person

Status: accepted · Date: 2026-12-17

## Context

Field accuracy alone rewards a system that guesses. In contract abstraction a wrong value nobody checks (a 60-day payment term recorded as 20) is far more expensive than a field a reviewer confirms. A liability cap written as "the greater of $750,000 and the Annual Fees paid in the prior twelve months" depends on fees paid at the time of a claim, which the agreement alone cannot settle.

## Decision

1. **Each field lands in one bucket:** correct, sent to review, or escaped (wrong and unflagged). Reports lead with escaped errors, then accuracy.
2. **A flagged field that a re-read resolves is accepted; one that it does not resolve goes to review.** A resolved field that turns out wrong still counts as escaped.
3. **A cap stated as "greater of" or "lesser of" is never auto-accepted,** even if a reader could compute one limb.

## Consequences

- Phase 1: 98.8% accuracy, one field in review, zero escaped, against 81.2% and fifteen escaped for the single pass.
- Review volume is a cost the report shows, so tightening thresholds is a visible trade, not a hidden one.

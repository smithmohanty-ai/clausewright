# DR-001: A fixed supervisor with narrow specialists, not a free-roaming agent

Status: accepted · Date: 2026-12-17

## Context

Designs with several cooperating agents fail often in published studies, mostly from loose hand-offs and loops nobody bounded. Contract abstraction does not need open-ended planning: every agreement needs the same eight fields, and the hard part is reading a few clauses correctly, not deciding what to do next.

## Decision

1. **The supervisor runs the same steps on every document:** gate, segment, route, flag, re-read, log. The order is code, not a prompt.
2. **A specialist is a manifest plus readers.** The manifest maps each field to one section. Adding a field is a manifest change and a reader, not new orchestration.
3. **Specialists get section pointers, never the whole document.** This keeps unrelated clauses (a dispute window in the definitions) away from a field, and keeps tokens proportional to what is read.
4. **One re-read per flagged field, then a person.** No retry loops.
5. **Every design change is scored against a single-pass baseline** that uses the same reader over the whole document, so gains come from the design and not from a better reader.

## Consequences

- Behaviour is predictable and testable offline; the ledger shows exactly which clause each value came from.
- A new document type needs a new gate rule, segmenter tweaks and manifests. That is deliberate: phase 1 proves one type end to end.

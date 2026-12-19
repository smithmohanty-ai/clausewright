# Clausewright

Clausewright turns a contract into typed fields, each tied to the clause it came from, and sends to a person only the fields a person must see.

## The document

**Contract**:
One agreement being abstracted.
_Avoid_: document, file, PDF

**Clause**:
A numbered section of a contract; the unit a field is read from.
_Avoid_: section, paragraph, chunk

**Amendment**:
A later clause or schedule that changes an earlier clause's terms.
_Avoid_: change, revision, addendum

**Unreadable page**:
A page with no usable text; any field that may live there needs a person.
_Avoid_: blank page, bad scan

## Reading

**Field**:
One typed value the abstract needs, such as payment terms or the liability cap.
_Avoid_: attribute, key, entity

**Manifest**:
The map from each field to the clause it is read from, for one document type.
_Avoid_: schema, template, config

**Reader**:
Something that reads one field from one clause and returns a value with evidence and confidence.
_Avoid_: model, extractor, agent

**Supervisor**:
The fixed sequence that gates, segments, routes, flags, re-reads and logs every contract.
_Avoid_: orchestrator, planner, agent

**Fast read**:
The first, cheap read of every field.
_Avoid_: first pass, draft

**Flag**:
A signal from the fast read that a field may be wrong.
_Avoid_: warning, alert, error

**Re-read**:
One targeted, more careful read of a flagged field, with a fallback chain of readers. Never repeated.
_Avoid_: retry, second pass, escalation

**Evidence**:
The exact contract words a value was read from.
_Avoid_: citation, source, span

**Grounded**:
A value whose evidence is in its clause and states that value.
_Avoid_: verified, supported, cited

**Words-vs-figure conflict**:
A clause that states one number in words and another in figures. Always decided by a person.
_Avoid_: mismatch, discrepancy

## Outcomes

**Accepted**:
A field taken from the fast read with no flag.

**Resolved**:
A flagged field the re-read settled.

**Override**:
A reviewer's correction to a value the contract does not state, recorded with a note saying where it comes from.
_Avoid_: force, manual value

**Review**:
The queue of fields a person must decide.
_Avoid_: HITL, exception queue, manual check

**Escaped error**:
A wrong value that reached the abstract without a person seeing it. The measure the design is judged on first.
_Avoid_: false accept, miss, silent error

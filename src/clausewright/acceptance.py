"""Acceptance policy: when a field's value may stand without a person.

This module owns the order of the checks and which text each check looks at. The
checks themselves (grounding, OCR repair, words-vs-figure) are small; what decides an
outcome is how they combine, so that lives here and nowhere else.

- ``fast_flag``: after the fast read, return why the field needs another look, or None.
- ``reread_view``: the text a re-read should see for a field (amendments applied, OCR
  repaired), and whether every amendment could be applied.
- ``reread_verdict``: after the re-read, whether its value may stand, and why not.
- ``supported_by``: does a contract text state a value (used for reviewer corrections).
"""

from __future__ import annotations

from dataclasses import dataclass

from .readers import Reading, confirmed_by_words, figure_conflicts, grounded, repair_ocr
from .segment import Document

# Flag kinds. A words-vs-figure conflict always goes to a person: no reader can tell
# which of the two numbers the parties meant.
MISSING_SECTION = "missing_section"
LOW_CONFIDENCE = "low_confidence"
AMENDED = "amended"
OCR = "ocr"
FIGURE_CONFLICT = "figure_conflict"
UNGROUNDED = "ungrounded"


@dataclass(frozen=True)
class Flag:
    kind: str
    reason: str


@dataclass(frozen=True)
class RereadView:
    text: str  # the clause as the re-read sees it: amended, OCR repaired
    ocr: bool
    amendments_applied: bool


def fast_flag(
    doc: Document,
    name: str,
    section: str,
    reading: Reading,
    clause_id: str | None,
    threshold: float,
    amended: set[str],
) -> Flag | None:
    clause = doc.clause(clause_id) if clause_id else None
    if section not in doc.sections and doc.unreadable_pages:
        return Flag(
            MISSING_SECTION, f"{section} not in the text ({'; '.join(doc.unreadable_pages)})"
        )
    if reading.confidence < threshold:
        return Flag(LOW_CONFIDENCE, reading.reason or "low confidence")
    if clause_id in amended:
        return Flag(AMENDED, f"amendment touches {clause_id}")
    if clause is not None and clause.ocr:
        return Flag(OCR, "clause is OCR text")
    if clause is not None and (conflicts := figure_conflicts(clause.text)):
        return Flag(FIGURE_CONFLICT, "words and figure disagree: " + ", ".join(conflicts))
    # Ground against the section the reader was given, not the whole contract: a figure
    # stated elsewhere does not support this field.
    if not grounded(name, reading.value, doc.section_text(section)):
        return Flag(UNGROUNDED, "value not found in its section")
    return None


def reread_view(doc: Document, section: str, clause_id: str | None) -> RereadView:
    """An amendment whose old text is not in the clause cannot be applied; the field then
    goes to review rather than being read from the unamended text."""
    clause = doc.clause(clause_id) if clause_id else None
    text, applied = None, True
    if clause is not None:
        text = clause.text
        for target, old, new in doc.amendments():
            if target != clause_id:
                continue
            if old in text:
                text = text.replace(old, new)
            else:
                applied = False
    text = text or doc.section_text(section)
    ocr = clause is not None and clause.ocr
    return RereadView(repair_ocr(text) if ocr else text, ocr, applied)


def reread_verdict(
    name: str,
    reading: Reading,
    view: RereadView,
    cited_text: str,
    threshold: float,
    flag: Flag,
) -> tuple[bool, str]:
    """``cited_text`` is any other section the re-read looked up; a value may be grounded
    there as well as in the clause."""
    if not view.amendments_applied:
        return False, "amendment text not found in the clause"
    if reading.confidence < threshold:
        return False, reading.reason or "still unsure"
    if conflicts := figure_conflicts(view.text):
        why = "a person decides which one controls"
        if flag.kind != FIGURE_CONFLICT:
            why = "words and figure disagree: " + ", ".join(conflicts) + "; " + why
        return False, why
    if view.ocr and not confirmed_by_words(reading.value, view.text):
        return False, "OCR figure with no words to confirm it"
    if not grounded(name, reading.value, view.text + cited_text):
        return False, "value not found in the clause or the sections it cited"
    return True, reading.reason or "still unsure"


def supported_by(name: str, value: object, text: str) -> bool:
    return grounded(name, value, text)

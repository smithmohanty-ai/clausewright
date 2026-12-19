"""Split an agreement into named sections and numbered clauses.

The supervisor passes section pointers to specialists, never the whole document.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

HEADING = re.compile(r"^(?:(\d+)\. ([A-Z][A-Z ]+)|(AMENDMENT NO\. \d+)|(SIGNATURES))$")
CLAUSE = re.compile(r"^(A?\d+\.\d+) (.*)$")
AMENDMENT = re.compile(r'Section (\d+\.\d+) is amended by replacing "(.+?)" with "(.+?)"\.')
FOOTER = re.compile(r"^Page \d+ of \d+$")
PAGE_MARK = re.compile(r"^\[Page (\d+): (.+)\]$")
NUMBERED = re.compile(r"^A?\d+\.\d+$")


@dataclass
class Clause:
    clause_id: str
    text: str
    line: int = -1  # 0-based line number in the source text, for the review screen
    ocr: bool = False  # the clause sits on a page whose text came from OCR


@dataclass
class Document:
    doc_id: str
    title: str
    sections: dict[str, list[Clause]] = field(default_factory=dict)
    unreadable_pages: list[str] = field(default_factory=list)  # "page 2: rotated scan, ..."

    def section_text(self, name: str) -> str:
        return "\n".join(c.text for c in self.sections.get(name, []))

    def clause(self, clause_id: str) -> Clause | None:
        for clauses in self.sections.values():
            for c in clauses:
                if c.clause_id == clause_id:
                    return c
        return None

    def clause_for(self, section: str, evidence: str) -> str | None:
        for c in self.sections.get(section, []):
            if evidence and evidence in c.text:
                return c.clause_id
        return None

    def amendments(self) -> list[tuple[str, str, str]]:
        """(clause_id, old text, new text) for every amendment clause, in order."""
        found = []
        for name, clauses in self.sections.items():
            if not name.startswith("AMENDMENT"):
                continue
            for c in clauses:
                m = AMENDMENT.search(c.text)
                if m:
                    found.append((m.group(1), m.group(2), m.group(3)))
        return found


def segment(doc_id: str, text: str) -> Document:
    lines = [ln.strip() for ln in text.splitlines()]
    title = next((ln for ln in lines if ln), "")
    doc = Document(doc_id=doc_id, title=title)
    current = "PREAMBLE"
    doc.sections[current] = []
    preamble_n = 0
    ocr = False
    for i, ln in enumerate(lines):
        if not ln or ln == title or FOOTER.match(ln):
            continue
        page = PAGE_MARK.match(ln)
        if page:
            kind = page.group(2)
            ocr = "OCR" in kind
            if "no text layer" in kind:
                doc.unreadable_pages.append(f"page {page.group(1)}: {kind}")
            continue
        h = HEADING.match(ln)
        if h:
            current = h.group(2) or h.group(3) or h.group(4)
            doc.sections.setdefault(current, [])
            continue
        m = CLAUSE.match(ln)
        if m:
            doc.sections[current].append(Clause(m.group(1), m.group(2), i, ocr))
            continue
        last = doc.sections[current][-1] if doc.sections[current] else None
        if last and NUMBERED.match(last.clause_id) and not last.text.endswith((".", ":", ";")):
            # A numbered clause cut by a page break: the rest belongs to it.
            last.text = f"{last.text} {ln}"
            last.ocr = last.ocr or ocr
            continue
        preamble_n += 1
        doc.sections[current].append(Clause(f"{current[:1]}{preamble_n}", ln, i, ocr))
    return doc


def clause_lines(doc: Document) -> dict[int, tuple[str, str]]:
    """Line number to (section, clause id), for every clause in the document."""
    return {
        c.line: (name, c.clause_id)
        for name, clauses in doc.sections.items()
        for c in clauses
        if c.line >= 0
    }

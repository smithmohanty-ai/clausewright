"""Score extractions against labels.

Each field lands in one bucket:
- correct: accepted or resolved value equals the label
- review: sent to a person (counted as not extracted, never as an error)
- escaped: a wrong value went through with no flag, the costly failure
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .pipeline import DocResult


@dataclass
class Score:
    correct: int = 0
    review: int = 0
    escaped: int = 0
    total: int = 0
    rereads: int = 0
    flagged: int = 0
    wrong_fields: list[str] = field(default_factory=list)

    def add(self, other: Score) -> None:
        self.correct += other.correct
        self.review += other.review
        self.escaped += other.escaped
        self.total += other.total
        self.rereads += other.rereads
        self.flagged += other.flagged
        self.wrong_fields += other.wrong_fields

    @property
    def accuracy(self) -> float:
        return self.correct / self.total if self.total else 0.0


def load_label(doc_path: Path) -> dict:
    return json.loads(doc_path.with_suffix(".label.json").read_text())


def score(result: DocResult, label: dict) -> Score:
    s = Score()
    for name, expected in label["fields"].items():
        s.total += 1
        got = result.fields.get(name)
        if got is None:
            s.escaped += 1
            s.wrong_fields.append(f"{result.doc_id}.{name}: missing")
            continue
        if got.flag_reason:
            s.flagged += 1
        if got.status == "resolved_by_reread":
            s.rereads += 1
        if got.status == "needs_review":
            s.review += 1
        elif got.value == expected:
            s.correct += 1
        else:
            s.escaped += 1
            s.wrong_fields.append(f"{result.doc_id}.{name}: got {got.value!r}, label {expected!r}")
    return s

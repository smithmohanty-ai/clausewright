"""Supervisor, specialists and the single-pass baseline.

The supervisor runs the same fixed steps on every document:

1. gate: is this a supply agreement? If not, reject it before any extraction.
2. segment: split into sections and clauses; collect amendments.
3. route: each specialist gets only the sections its manifest points at.
4. flag: a field is flagged when its reader is unsure or an amendment touches its clause.
5. re-read: each flagged field gets one targeted re-read of its clause (amendments applied,
   cross-references followed). Still unsure after that, it goes to a reviewer.

The baseline reads the whole document in one pass with the same fast reader, with no
routing, flags or re-reads, so the difference measures the design rather than the reader.
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from .readers import (
    CAREFUL,
    FAST,
    Reading,
    confirmed_by_words,
    figure_conflicts,
    grounded,
    repair_ocr,
)
from .segment import Document, segment

# A re-read chain: (label, field name -> reader). The first that answers wins; the local
# careful reader is always last, so a hosted reader that times out falls back to it.
CarefulChain = list[tuple[str, Mapping[str, Callable]]]

DEFAULT_RATES = {
    "input_per_million_usd": 3.0,
    "output_per_million_usd": 15.0,
    "chars_per_token": 4,
    "instruction_tokens_per_call": 150,
    "output_tokens_per_field": 25,
}


@dataclass
class FieldResult:
    value: object
    status: str  # accepted | resolved_by_reread | needs_review
    confidence: float
    clause_id: str | None = None
    flag_reason: str | None = None
    first_value: object = None  # what the fast pass read, kept when a re-read replaces it
    first_confidence: float | None = None


@dataclass
class DocResult:
    doc_id: str
    status: str  # extracted | rejected
    fields: dict[str, FieldResult] = field(default_factory=dict)
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    ms: float = 0.0
    steps: list[dict] = field(default_factory=list)


def load_manifests() -> list[dict]:
    folder = resources.files("clausewright") / "manifests"
    found = [json.loads(p.read_text()) for p in folder.iterdir() if p.name.endswith(".json")]
    return sorted(found, key=lambda m: m["name"], reverse=True)


def load_rates(path: Path | None) -> dict:
    if path and path.exists():
        return DEFAULT_RATES | json.loads(path.read_text())
    return dict(DEFAULT_RATES)


class Meter:
    def __init__(self, rates: dict):
        self.rates = rates

    def tokens(self, text: str) -> int:
        return math.ceil(len(text) / self.rates["chars_per_token"])

    def call(self, text: str, n_fields: int) -> tuple[int, int, float]:
        t_in = self.rates["instruction_tokens_per_call"] + self.tokens(text)
        t_out = self.rates["output_tokens_per_field"] * n_fields
        cost = (
            t_in * self.rates["input_per_million_usd"]
            + t_out * self.rates["output_per_million_usd"]
        ) / 1_000_000
        return t_in, t_out, cost


def _amended_clause_text(doc: Document, clause_id: str) -> tuple[str | None, bool]:
    """The clause with its amendments applied, and whether every amendment applied.

    An amendment whose old text is not in the clause cannot be applied; the field
    then goes to review rather than being read from the unamended text.
    """
    clause = doc.clause(clause_id)
    if clause is None:
        return None, True
    text = clause.text
    applied = True
    for target, old, new in doc.amendments():
        if target != clause_id:
            continue
        if old in text:
            text = text.replace(old, new)
        else:
            applied = False
    return text, applied


class ReaderTimeout(TimeoutError):
    pass


def _call(fn: Callable, args: tuple, timeout_s: float | None):
    if timeout_s is None:
        return fn(*args)
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        return pool.submit(fn, *args).result(timeout=timeout_s)
    except FutureTimeout:
        raise ReaderTimeout(f"no answer in {timeout_s:g}s") from None
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


class Supervisor:
    def __init__(
        self,
        manifests: list[dict],
        meter: Meter,
        max_rereads: int | None = None,
        careful: CarefulChain | None = None,
        reread_timeout_s: float | None = None,
    ):
        self.manifests = manifests
        self.meter = meter
        self.max_rereads = max_rereads
        self.careful: CarefulChain = careful or [("local", CAREFUL)]
        self.reread_timeout_s = reread_timeout_s

    def _careful_read(self, name: str, text: str, lookup) -> tuple[Reading | None, list[str]]:
        """Try each reader in the chain; return the first answer and what failed before it."""
        failures = []
        for label, readers in self.careful:
            try:
                return _call(readers[name], (text, lookup), self.reread_timeout_s), failures
            except Exception as exc:  # a reader outage never becomes a value
                failures.append(f"{label}: {type(exc).__name__}")
        return None, failures

    def _record(self, result: DocResult, step: str, text: str, n_fields: int, t0: float, **kw):
        t_in, t_out, cost = self.meter.call(text, n_fields) if text else (0, 0, 0.0)
        ms = (time.perf_counter() - t0) * 1000
        result.tokens_in += t_in
        result.tokens_out += t_out
        result.cost_usd += cost
        result.steps.append(
            {
                "step": step,
                "tokens_in": t_in,
                "tokens_out": t_out,
                "cost_usd": cost,
                "ms": ms,
            }
            | kw
        )

    def run(self, doc_id: str, text: str) -> DocResult:
        start = time.perf_counter()
        result = DocResult(doc_id=doc_id, status="extracted")

        t0 = time.perf_counter()
        doc = segment(doc_id, text)
        is_supply = doc.title.strip().upper() == "SUPPLY AGREEMENT"
        self._record(
            result,
            "gate",
            "",
            0,
            t0,
            pass_="gate",
            target="title",
            detail=f"title={doc.title!r} -> {'supply_agreement' if is_supply else 'rejected'}",
        )
        if not is_supply:
            result.status = "rejected"
            result.ms = (time.perf_counter() - start) * 1000
            return result

        amended = {target for target, _, _ in doc.amendments()}
        flagged: list[tuple[dict, str, str, str]] = []

        for manifest in self.manifests:
            t0 = time.perf_counter()
            sections = sorted(set(manifest["fields"].values()))
            routed = "\n".join(doc.section_text(s) for s in sections)
            threshold = manifest["confidence_threshold"]
            for name, section in manifest["fields"].items():
                reading: Reading = FAST[name](doc.section_text(section))
                clause_id = doc.clause_for(section, reading.evidence)
                clause = doc.clause(clause_id) if clause_id else None
                reason = None
                if section not in doc.sections and doc.unreadable_pages:
                    reason = f"{section} not in the text ({'; '.join(doc.unreadable_pages)})"
                elif reading.confidence < threshold:
                    reason = reading.reason or "low confidence"
                elif clause_id in amended:
                    reason = f"amendment touches {clause_id}"
                elif clause is not None and clause.ocr:
                    reason = "clause is OCR text"
                elif clause is not None and figure_conflicts(clause.text):
                    reason = "words and figure disagree: " + ", ".join(
                        figure_conflicts(clause.text)
                    )
                elif not grounded(name, reading.value, doc.section_text(section)):
                    # Ground against the section the reader was given, not the whole
                    # contract: a figure stated elsewhere does not support this field.
                    reason = "value not found in its section"
                result.fields[name] = FieldResult(
                    reading.value, "accepted", reading.confidence, clause_id, reason
                )
                if reason:
                    flagged.append((manifest, name, section, reason))
            self._record(
                result,
                "extract",
                routed,
                len(manifest["fields"]),
                t0,
                specialist=manifest["name"],
                pass_="fast",
                target=",".join(sections),
                detail=f"{len(manifest['fields'])} fields",
            )

        for manifest, name, section, reason in flagged:
            limit = manifest["max_rereads"] if self.max_rereads is None else self.max_rereads
            prior = result.fields[name]
            if limit < 1 or not doc.section_text(section):
                # Nothing to re-read when the section never made it into the text.
                prior.status = "needs_review"
                continue
            t0 = time.perf_counter()
            clause_id = prior.clause_id or self._clause_for_field(doc, section, name)
            amended, amendments_applied = (
                _amended_clause_text(doc, clause_id) if clause_id else (None, True)
            )
            clause_text = amended or doc.section_text(section)
            clause = doc.clause(clause_id) if clause_id else None
            ocr = clause is not None and clause.ocr
            if ocr:
                clause_text = repair_ocr(clause_text)
            looked_up: list[str] = []

            def lookup(section_name: str, _seen=looked_up) -> str:
                _seen.append(section_name)
                return doc.section_text(section_name)

            reading, failures = self._careful_read(name, clause_text, lookup)
            if reading is None:
                reading = Reading(None, 0.0, reason="re-read failed: " + "; ".join(failures))
            target_text = clause_text + "".join(doc.section_text(s) for s in looked_up)
            ok = reading.confidence >= manifest["confidence_threshold"] and amendments_applied
            why = reading.reason or "still unsure"
            conflicts = figure_conflicts(clause_text)
            if not amendments_applied:
                why = "amendment text not found in the clause"
            elif ok and conflicts:
                why = "a person decides which one controls"
                if "disagree" not in reason:
                    why = "words and figure disagree: " + ", ".join(conflicts) + "; " + why
                ok = False
            elif ok and ocr and not confirmed_by_words(reading.value, clause_text):
                ok, why = False, "OCR figure with no words to confirm it"
            elif ok and not grounded(name, reading.value, target_text):
                ok, why = False, "value not found in the clause or the sections it cited"
            result.fields[name] = FieldResult(
                reading.value,
                "resolved_by_reread" if ok else "needs_review",
                reading.confidence,
                clause_id,
                reason if ok else f"{reason}; {why}",
                first_value=prior.value,
                first_confidence=prior.confidence,
            )
            self._record(
                result,
                "reread",
                target_text,
                1,
                t0,
                specialist=manifest["name"],
                pass_="careful",
                target=clause_id or section,
                detail=f"{name}: {reason}"
                + (f"; followed {', '.join(looked_up)}" if looked_up else "")
                + (f"; fell back after {', '.join(failures)}" if failures else ""),
            )

        result.ms = (time.perf_counter() - start) * 1000
        return result

    @staticmethod
    def _clause_for_field(doc: Document, section: str, name: str) -> str | None:
        """When the fast reader found nothing, point the re-read at the likeliest clause."""
        hints = {
            "effective_date": "as of",
            "initial_term_months": "initial term",
            "renewal_notice_days": "renew",
            "payment_terms_days": "shall pay",
            "liability_cap_usd": "liability",
        }
        hint = hints.get(name, "")
        for c in doc.sections.get(section, []):
            if hint and hint in c.text:
                return c.clause_id
        return None


def run_baseline(doc_id: str, text: str, meter: Meter) -> DocResult:
    """One pass over the whole document: same fast reader, no routing, no re-read."""
    start = time.perf_counter()
    result = DocResult(doc_id=doc_id, status="extracted")
    for name, reader in FAST.items():
        reading = reader(text)
        result.fields[name] = FieldResult(reading.value, "accepted", reading.confidence)
    t_in, t_out, cost = meter.call(text, len(FAST))
    result.tokens_in, result.tokens_out, result.cost_usd = t_in, t_out, cost
    result.ms = (time.perf_counter() - start) * 1000
    result.steps.append(
        {
            "step": "extract",
            "pass_": "single",
            "target": "whole document",
            "tokens_in": t_in,
            "tokens_out": t_out,
            "cost_usd": cost,
            "ms": result.ms,
        }
    )
    return result

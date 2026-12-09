"""Provenance: every drawn element must resolve to a locator in the real material.

The registry is the anti-hallucination gate.  An element is only ``verified`` when its
quoted evidence is actually found in the source text (whitespace/punctuation-normalised),
or when it names a cell that exists in the source table.  Anything else is kept but
marked ``unverified`` and listed in ``result.json``, so a reviewer sees the gap instead
of a confident-looking figure.

Locators are deliberately boring and re-checkable by a human::

    {"id": "p1", "doc": "paper.pdf", "kind": "text", "page": 3,
     "quote": "TNF-alpha activates NF-kB signalling", "verified": true}
    {"id": "p2", "doc": "figure03_data.csv", "kind": "table", "row": 12,
     "column": "expression", "value": "12.4", "verified": true}
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, Iterable, List, Optional, Tuple

from . import contract

_WS = re.compile(r"[\s\u00a0]+")
_PUNCT = re.compile(r"[\u2018\u2019\u201c\u201d\u2014\-_,;:()\[\]{}]", )


def _norm(s: str) -> str:
    s = _WS.sub(" ", str(s))
    s = _PUNCT.sub("", s)
    return s.strip().lower()


@dataclass
class Locator:
    id: str
    doc: str
    kind: str = "text"                 # text | table | image | derived
    page: Optional[int] = None
    para: Optional[int] = None
    quote: str = ""
    row: Optional[int] = None
    column: str = ""
    value: str = ""
    verified: bool = False
    note: str = ""

    def as_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        return {k: v for k, v in d.items() if v not in (None, "", False) or k in
                ("id", "doc", "kind", "verified")}


@dataclass
class SourceIndex:
    case_dir: str
    docs: Dict[str, str] = field(default_factory=dict)          # name -> normalized text
    raw_text: Dict[str, str] = field(default_factory=dict)      # name -> original text
    tables: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    locators: Dict[str, Locator] = field(default_factory=dict)
    _seq: int = 0
    warnings: List[str] = field(default_factory=list)

    # ------------------------------------------------------------------ build
    @classmethod
    def from_case(cls, case: "contract.Case", max_docs: int = 12) -> "SourceIndex":
        idx = cls(case_dir=case.input_dir)
        for m in case.materials:
            if not m.exists or m.bytes == 0:
                continue
            if m.kind == "table":
                try:
                    idx.tables[m.name] = contract.read_table(m.path)
                except Exception as exc:
                    idx.warnings.append(f"table unreadable: {m.name}: {exc}")
            elif m.kind in {"text", "document"} and len(idx.docs) < max_docs:
                try:
                    txt = contract.read_text(m.path)
                except Exception as exc:
                    idx.warnings.append(f"document unreadable: {m.name}: {exc}")
                    continue
                if txt.startswith("[") and "unavailable" in txt[:80]:
                    idx.warnings.append(f"{m.name}: {txt}")
                    continue
                idx.raw_text[m.name] = txt
                idx.docs[m.name] = _norm(txt)
        if not idx.docs and not idx.tables:
            idx.warnings.append("no readable material found; every element will be unverified")
        return idx

    # ------------------------------------------------------------- locator API
    def _next_id(self) -> str:
        self._seq += 1
        return f"p{self._seq}"

    def cite_text(self, doc: str, quote: str, page: Optional[int] = None,
                  para: Optional[int] = None, allow_partial: bool = True) -> Locator:
        """Bind a quote to a document and *verify it is there*."""
        lid = self._next_id()
        verified = False
        note = ""
        norm_doc = self.docs.get(doc, "")
        nq = _norm(quote)
        if doc not in self.docs:
            note = f"document {doc!r} not readable; quote cannot be verified"
        elif not nq:
            note = "empty quote"
        elif nq in norm_doc:
            verified = True
            if page is None and para is None:
                page, para = self._locate(doc, quote)
        elif allow_partial:
            frag = self._best_fragment(nq, norm_doc)
            if frag:
                verified = True
                note = f"matched on fragment: {frag!r}"
                quote = frag
                if page is None and para is None:
                    page, para = self._locate(doc, frag)
        if not verified and not note:
            note = "quote not found in source (kept as unverified)"
        loc = Locator(id=lid, doc=doc, kind="text", page=page, para=para,
                      quote=quote, verified=verified, note=note)
        self.locators[lid] = loc
        return loc

    def cite_cell(self, table: str, row: int, column: str) -> Locator:
        lid = self._next_id()
        tbl = self.tables.get(table, {})
        cols = [str(c) for c in tbl.get("columns", [])]
        rows = tbl.get("rows", [])
        verified = False
        value = ""
        note = ""
        if not tbl:
            note = f"table {table!r} not readable"
        elif column not in cols:
            note = f"column {column!r} absent from {table}"
        elif row < 0 or row >= len(rows):
            note = f"row {row} out of range for {table} ({len(rows)} rows)"
        else:
            value = str(rows[row][cols.index(column)])
            verified = value not in ("", "None", "nan")
            if not verified:
                note = "cell is empty"
        loc = Locator(id=lid, doc=table, kind="table", row=row, column=column,
                      value=value, verified=verified, note=note)
        self.locators[lid] = loc
        return loc

    def cite_derived(self, description: str, based_on: Iterable[str] = ()) -> Locator:
        """A value computed by the Skill (e.g. a normalised axis range)."""
        lid = self._next_id()
        deps = list(based_on)
        verified = all(self.locators.get(d) is not None and self.locators[d].verified
                       for d in deps) if deps else False
        loc = Locator(id=lid, doc="<derived>", kind="derived", quote=description,
                      verified=verified,
                      note=("computed from " + ", ".join(deps)) if deps else
                           "computed with no upstream locator")
        self.locators[lid] = loc
        return loc

    # --------------------------------------------------------------- helpers
    def _locate(self, doc: str, quote: str) -> Tuple[Optional[int], Optional[int]]:
        raw = self.raw_text.get(doc, "")
        if not raw:
            return None, None
        pos = raw.find(quote)
        if pos < 0:
            return None, None
        page = None
        markers = [(m.start(), int(m.group(1))) for m in
                   re.finditer(r"\[\[page (\d+)\]\]", raw)]
        for start, num in markers:
            if start <= pos:
                page = num
        before = raw[:pos]
        para = before.count("\n\n") + 1
        return page, para

    @staticmethod
    def _best_fragment(target: str, haystack: str, min_len: int = 24,
                       max_len: int = 120) -> str:
        """Longest exact substring of ``target`` present in ``haystack`` (for quotes
        that the agent paraphrased slightly around the edges)."""
        if not target or not haystack:
            return ""
        lo, hi = min_len, min(max_len, len(target))
        best = ""
        # binary-search-ish scan from long to short, bounded number of probes
        step = max(1, (hi - lo) // 8)
        for length in range(hi, lo - 1, -step):
            for start in range(0, max(1, len(target) - length + 1), max(1, length // 3)):
                chunk = target[start:start + length]
                if len(chunk) >= min_len and chunk in haystack:
                    best = chunk
                    break
            if best:
                break
        return best

    def sentences(self, doc: str, limit: int = 4000) -> List[str]:
        return [s for s in contract.iter_sentences(self.raw_text.get(doc, ""))
                if len(s) > 2][:limit]

    def find(self, terms: Iterable[str], doc: Optional[str] = None,
             limit: int = 20) -> List[Tuple[str, str]]:
        """Sentences mentioning any term -> (doc, sentence).  Used to pick locators."""
        terms_l = [t.lower() for t in terms if t]
        hits: List[Tuple[str, str]] = []
        for name in ([doc] if doc else list(self.raw_text)):
            for s in self.sentences(name):
                low = s.lower()
                if any(t in low for t in terms_l):
                    hits.append((name, s.strip()))
                    if len(hits) >= limit:
                        return hits
        return hits

    def table_column(self, table: str, column: str) -> List[Tuple[int, str]]:
        tbl = self.tables.get(table, {})
        cols = [str(c) for c in tbl.get("columns", [])]
        if column not in cols:
            return []
        i = cols.index(column)
        return [(r, row[i]) for r, row in enumerate(tbl.get("rows", []))]

    # ---------------------------------------------------------------- verify
    def verify_all(self) -> Dict[str, int]:
        ok = sum(1 for l in self.locators.values() if l.verified)
        return {"total": len(self.locators), "verified": ok,
                "unverified": len(self.locators) - ok}

    def require(self, *ids: str) -> List[str]:
        """Provenance ids that failed verification — the caller must report these."""
        return [i for i in ids if not (self.locators.get(i) and self.locators[i].verified)]

    def evidence(self) -> List[Dict[str, Any]]:
        return [l.as_dict() for l in self.locators.values()]

    def provenance_for(self, ids: Iterable[str]) -> List[Dict[str, Any]]:
        return [self.locators[i].as_dict() for i in ids if i in self.locators]

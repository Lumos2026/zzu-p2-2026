"""Reviewer-facing manifests.

The figure itself is not the deliverable on its own: the rubric asks whether another
person can take the drawing apart, check every entity and every arrow against the
source, and confirm which file version and export settings produced it.  A JSON scene
dump answers none of that for a human, so this module emits:

``elements.csv``      one row per drawn element, with the sentence it came from
``evidence_map.json``  the same content, nested, plus input hashes and export params

Both are derived from the scene and the locator registry — never written by hand, so
they cannot drift from what was actually rendered.
"""

from __future__ import annotations

import csv
import hashlib
import os
from typing import Any, Dict, Iterable, List, Optional, Sequence

from . import ir

CSV_FIELDS = [
    "element_id", "kind", "label", "role_or_type", "shape", "compartment",
    "polarity", "evidence_ids", "evidence_quote", "evidence_page", "verified",
    "position_mm", "size_mm", "notes",
]

KIND_LABEL = {
    "node": "entity",
    "edge": "relation",
    "legend": "legend",
    "text": "annotation",
    "chart": "data_chart",
}


def _sha256(path: str) -> str:
    try:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return ""


def input_fingerprint(idx: "Any") -> List[Dict[str, Any]]:
    """Hash every material actually read, so a result can be tied to exact inputs."""
    out: List[Dict[str, Any]] = []
    seen = set()
    for name, text in idx.raw_text.items():
        path = _path_of(idx, name)
        if path in seen:
            continue
        seen.add(path)
        out.append({"file": name, "bytes": len(text.encode("utf-8")),
                    "sha256": _sha256(path) if path else "",
                    "read_as": "text", "chars": len(text)})
    for name, table in idx.tables.items():
        path = _path_of(idx, name)
        if path in seen:
            continue
        seen.add(path)
        out.append({"file": name, "rows": int(table.get("n") or len(table.get("rows") or [])),
                    "columns": [str(c) for c in (table.get("columns") or [])],
                    "sha256": _sha256(path) if path else "",
                    "read_as": "table"})
    return out


def _path_of(idx: "Any", name: str) -> str:
    for m in getattr(getattr(idx, "case", None), "materials", []) or []:
        if m.name == name:
            return getattr(m, "path", "")
    case = getattr(idx, "case", None)
    base = getattr(case, "input_dir", "") or getattr(idx, "case_dir", "")
    return os.path.join(base, name) if base else ""


def _locator(idx: "Any", lid: str) -> Dict[str, Any]:
    loc = (getattr(idx, "locators", {}) or {}).get(lid)
    if loc is None:
        return {}
    d = loc.as_dict() if hasattr(loc, "as_dict") else dict(loc)
    return d


def _first_quote(idx: "Any", ids: Sequence[str]) -> Dict[str, Any]:
    for lid in ids:
        d = _locator(idx, lid)
        if d:
            return d
    return {}


def elements(scene: ir.Scene, idx: "Any") -> List[Dict[str, Any]]:
    """One flat record per drawn element, in drawing order."""
    rows: List[Dict[str, Any]] = []
    for n in scene.nodes:
        prov = list(getattr(n, "prov", []) or [])
        q = _first_quote(idx, prov)
        rows.append({
            "element_id": n.id, "kind": KIND_LABEL["node"],
            "label": (n.label + (f" / {n.sublabel}" if n.sublabel else "")),
            "role_or_type": n.role or "",
            "shape": n.shape or "",
            "compartment": getattr(n, "compartment", "") or "",
            "polarity": "",
            "evidence_ids": " ".join(prov),
            "evidence_quote": (q.get("quote") or "")[:240],
            "evidence_page": q.get("page") or "",
            "verified": "yes" if (prov and all(
                _locator(idx, p).get("verified", False) for p in prov)) else
                        ("unverified" if prov else "none"),
            "position_mm": f"{n.x:.1f},{n.y:.1f}",
            "size_mm": f"{n.w:.1f}x{n.h:.1f}",
            "notes": "",
        })
    for e in scene.edges:
        prov = list(getattr(e, "prov", []) or [])
        q = _first_quote(idx, prov)
        spec = ir.RELATION_KINDS.get(e.kind, {})
        frm = scene.by_id(e.frm).label if scene.node_map().get(e.frm) else e.frm
        to = scene.by_id(e.to).label if scene.node_map().get(e.to) else e.to
        rows.append({
            "element_id": e.id, "kind": KIND_LABEL["edge"],
            "label": f"{frm} -> {to}" + (f" [{e.label}]" if e.label else ""),
            "role_or_type": e.kind or "",
            "shape": spec.get("head", ""),
            "compartment": "",
            "polarity": spec.get("polarity", "") or "",
            "evidence_ids": " ".join(prov),
            "evidence_quote": (q.get("quote") or "")[:240],
            "evidence_page": q.get("page") or "",
            "verified": "yes" if (prov and all(
                _locator(idx, p).get("verified", False) for p in prov)) else
                        ("unverified" if prov else "none"),
            "position_mm": f"{e.via[0][0]:.1f},{e.via[0][1]:.1f}" if e.via else "",
            "size_mm": "",
            "notes": spec.get("label", ""),
        })
    for lg in scene.legends:
        rows.append({
            "element_id": lg.id, "kind": KIND_LABEL["legend"],
            "label": f"{len(lg.items)} entries" + (f": {lg.title}" if lg.title else ""),
            "role_or_type": "relation_legend", "shape": "",
            "compartment": "", "polarity": "",
            "evidence_ids": "", "evidence_quote": "",
            "evidence_page": "",
            "verified": "derived",
            "position_mm": f"{lg.x:.1f},{lg.y:.1f}", "size_mm": "",
            "notes": "; ".join(f"{i.get('kind')}={i.get('text')}" for i in lg.items)[:240],
        })
    for tb in scene.texts:
        prov = list(getattr(tb, "prov", []) or [])
        q = _first_quote(idx, prov)
        rows.append({
            "element_id": tb.id, "kind": KIND_LABEL["text"],
            "label": (tb.text or "")[:120],
            "role_or_type": tb.kind or "", "shape": "",
            "compartment": "", "polarity": "",
            "evidence_ids": " ".join(prov),
            "evidence_quote": (q.get("quote") or "")[:240],
            "evidence_page": q.get("page") or "",
            "verified": "yes" if prov and all(
                _locator(idx, p).get("verified", False) for p in prov) else
                        ("unverified" if prov else "none"),
            "position_mm": f"{tb.x:.1f},{tb.y:.1f}",
            "size_mm": f"{tb.w:.1f}x{tb.h:.1f}", "notes": "",
        })
    for c in scene.charts:
        prov = list(getattr(c, "prov", []) or [])
        q = _first_quote(idx, prov)
        rows.append({
            "element_id": c.id, "kind": KIND_LABEL["chart"],
            "label": c.title or c.id,
            "role_or_type": c.chart_type or "",
            "shape": "",
            "compartment": "", "polarity": "",
            "evidence_ids": " ".join(prov),
            "evidence_quote": (q.get("quote") or "")[:240],
            "evidence_page": q.get("page") or "",
            "verified": "yes" if prov and all(
                _locator(idx, p).get("verified", False) for p in prov) else
                        ("unverified" if prov else "none"),
            "position_mm": f"{c.x:.1f},{c.y:.1f}",
            "size_mm": f"{c.w:.1f}x{c.h:.1f}",
            "notes": f"source_table={c.source_table or ''}; "
                     f"series={'; '.join(s.name for s in c.series)}"[:240],
        })
    return rows


def write_csv(rows: Sequence[Dict[str, Any]], path: str) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in CSV_FIELDS})
    return path


def build(scene: ir.Scene, idx: "Any", exports: Sequence[Dict[str, Any]],
          renderer: str, outputs: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """The full review pack: inputs, elements, legend rationale, export params."""
    rows = elements(scene, idx)
    by_kind: Dict[str, int] = {}
    for r in rows:
        by_kind[r["kind"]] = by_kind.get(r["kind"], 0) + 1
    unverified = [r["element_id"] for r in rows if r["verified"] == "unverified"]
    no_evidence = [r["element_id"] for r in rows
                   if r["verified"] == "none" and r["kind"] in ("entity", "relation")]

    legend_rationale = []
    for lg in scene.legends:
        present = {e.kind for e in scene.edges}
        legend_rationale.append({
            "legend_id": lg.id,
            "title": lg.title,
            "entries": [{"kind": i.get("kind"), "text": i.get("text"),
                         "drawn_in_figure": bool(i.get("kind") in present)}
                        for i in lg.items],
            "relation_kinds_present": sorted(present),
            "consistent": all(i.get("kind") in present for i in lg.items) and
                          present == {i.get("kind") for i in lg.items if i.get("kind")},
        })

    return {
        "schema": "p2core.review/1",
        "case_id": getattr(getattr(idx, "case", None), "case_id", ""),
        "inputs": input_fingerprint(idx),
        "counts": {"total": len(rows), **by_kind},
        "coverage": {
            "entities_with_evidence": sum(1 for r in rows if r["kind"] == "entity"
                                          and r["evidence_ids"]),
            "relations_with_evidence": sum(1 for r in rows if r["kind"] == "relation"
                                           and r["evidence_ids"]),
            "entities_without_evidence": no_evidence,
            "unverified_elements": unverified,
        },
        "legend_rationale": legend_rationale,
        "export": {
            "renderer": renderer,
            "artboard_mm": [scene.w, scene.h],
            "raster_dpi": scene.dpi,
            "colour_space": "sRGB",
            "fonts": {
                "latin": getattr(scene, "font_family", "") or "DejaVu Sans, Arial",
                "cjk": getattr(scene, "cjk_font_family", "") or "Noto Sans CJK SC",
                "text_is_live_text": True,
            },
            "files": list(outputs),
        },
        "elements": rows,
    }

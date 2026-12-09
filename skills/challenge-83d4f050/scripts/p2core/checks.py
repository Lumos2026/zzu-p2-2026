"""Linters.  Findings, not opinions.

Every check returns a structured finding::

    {"code": "C003", "severity": "error"|"warn"|"info",
     "where": "n3", "message": "...", "fix": "..."}

The Skill runs these *before* exporting, fixes what it can deterministically, re-runs,
and writes the residue into ``result.json`` (``checks`` + ``uncertainty``).  That is the
difference between "the figure looks fine" and "the figure was inspected".
"""

from __future__ import annotations

import math
import re
import shutil
import subprocess
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .ir import (Chart, Node, RELATION_KINDS, Scene, edge_points, estimate_text_width,
                 polyline_length, segments_cross, text_block_height, wrap_text)

MIN_FONT_PT = 6.0          # below this a journal figure is unreadable at 1:1
MIN_STROKE_MM = 0.2
MIN_NODE_PAD_MM = 1.6


def _f(code: str, sev: str, where: str, msg: str, fix: str = "") -> Dict[str, str]:
    return {"code": code, "severity": sev, "where": where, "message": msg, "fix": fix}


def _overlap_area(a: Node, b: Node) -> float:
    dx = min(a.x + a.w, b.x + b.w) - max(a.x, b.x)
    dy = min(a.y + a.h, b.y + b.h) - max(a.y, b.y)
    return max(0.0, dx) * max(0.0, dy)


def _rects_overlap(a: Tuple[float, float, float, float],
                   b: Tuple[float, float, float, float]) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay)


# --------------------------------------------------------------------- scene
def lint_scene(scene: Scene) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    ids: Dict[str, int] = {}
    for obj in [*scene.nodes, *scene.edges, *scene.legends, *scene.texts, *scene.charts]:
        ids[obj.id] = ids.get(obj.id, 0) + 1
    for oid, n in ids.items():
        if n > 1:
            out.append(_f("C006", "error", oid, f"duplicate element id used {n} times",
                          "make ids unique; provenance joins on id"))

    for n in scene.nodes:
        if n.x < -0.01 or n.y < -0.01 or n.x + n.w > scene.w + 0.01 or n.y + n.h > scene.h + 0.01:
            out.append(_f("C001", "error", n.id,
                          f"node {n.id!r} extends outside the {scene.w}x{scene.h} canvas",
                          "move it inside or grow the canvas"))
        st = n.style.resolved(n.role)
        if st.font_size < MIN_FONT_PT:
            out.append(_f("C012", "warn", n.id,
                          f"font {st.font_size}pt below the {MIN_FONT_PT}pt print floor",
                          "raise to >=6pt or enlarge the node"))
        if st.stroke and st.stroke != "none" and st.stroke_width < MIN_STROKE_MM:
            out.append(_f("C013", "warn", n.id,
                          f"stroke {st.stroke_width}mm below {MIN_STROKE_MM}mm",
                          "raise stroke width for print"))
        if not n.label.strip() and n.shape != "none" and n.role != "group":
            out.append(_f("C007", "warn", n.id, "shape without a label",
                          "label it or mark role=group"))
        # text fit
        inner_w = max(n.w - 2 * MIN_NODE_PAD_MM, 2.0)
        fs = st.font_size
        need = text_block_height(n.label, inner_w, fs)
        if n.sublabel:
            need += text_block_height(n.sublabel, inner_w, max(fs - 1.2, 5.4))
        if need > max(n.h - 1.2, 1.0):
            out.append(_f("C003", "error", n.id,
                          f"label needs ~{need:.1f}mm but node is {n.h:.1f}mm tall",
                          "grow the node, shorten the label, or split it"))
        widest = 0.0
        for line in (wrap_text(n.label, inner_w, fs) + wrap_text(n.sublabel, inner_w, max(fs - 1.2, 5.4))):
            widest = max(widest, estimate_text_width(line, fs))
        if widest > n.w - 0.6:
            out.append(_f("C003b", "warn", n.id,
                          f"longest line ~{widest:.1f}mm vs node width {n.w:.1f}mm",
                          "widen the node or reduce font"))

    for i, a in enumerate(scene.nodes):
        for b in scene.nodes[i + 1:]:
            if a.role == "group" or b.role == "group":
                continue
            area = _overlap_area(a, b)
            if area > 0.05:
                out.append(_f("C002", "error", f"{a.id}/{b.id}",
                              f"nodes overlap by {area:.1f}mm^2",
                              "re-layout: separate them on a grid"))

    node_by_id = scene.node_map()
    geometry: List[Tuple[str, List[Tuple[float, float]]]] = []
    for e in scene.edges:
        if e.frm not in node_by_id or e.to not in node_by_id:
            out.append(_f("C004", "error", e.id, "edge endpoint missing", "fix the endpoint id"))
            continue
        geometry.append((e.id, edge_points(scene, e)))
        if not (e.prov or e.kind == "contain"):
            out.append(_f("C011", "info", e.id,
                          f"relation {e.kind!r} has no provenance",
                          "bind it to the sentence/row that states the relation"))
    # readability: crossings
    cross = 0
    for i in range(len(geometry)):
        for j in range(i + 1, len(geometry)):
            (id_a, pa), (id_b, pb) = geometry[i], geometry[j]
            for s in range(len(pa) - 1):
                for t in range(len(pb) - 1):
                    if segments_cross(pa[s], pa[s + 1], pb[t], pb[t + 1]):
                        cross += 1
                        if cross <= 4:
                            out.append(_f("C009", "warn", f"{id_a}/{id_b}",
                                          "two relation lines cross",
                                          "reorder nodes or add waypoints to reduce crossings"))
    if cross > 4:
        out.append(_f("C009b", "warn", "scene", f"{cross} line crossings total",
                      "consider a layered layout (sources -> mediators -> outputs)"))

    # legend completeness against what is actually drawn
    used = {e.kind for e in scene.edges}
    if used:
        declared = set()
        for lg in scene.legends:
            for item in lg.items:
                if item.get("kind"):
                    declared.add(item["kind"])
        missing = used - declared
        extra = declared - used
        if missing and scene.legends:
            out.append(_f("C008", "error", "legend",
                          f"legend omits relation kinds actually drawn: {sorted(missing)}",
                          "add them — a legend that disagrees with the figure is a hard reviewer flag"))
        if extra:
            out.append(_f("C008b", "error", "legend",
                          f"legend lists relation kinds not drawn: {sorted(extra)}",
                          "remove them or draw the missing relation"))
        if missing and not scene.legends:
            out.append(_f("C008c", "warn", "scene",
                          f"relations drawn with no legend: {sorted(used)}",
                          "add a legend when more than one relation type is drawn"))

    # direction sanity: a cycle of activation edges is legal (feedback), but flag it
    adj: Dict[str, List[str]] = {}
    for e in scene.edges:
        if e.kind in {"activate", "inhibit", "flow", "signal", "catalyze", "promote"}:
            adj.setdefault(e.frm, []).append(e.to)
    if _has_cycle(adj):
        out.append(_f("C005", "info", "scene",
                      "directed relations form a cycle (feedback loop?)",
                      "confirm with the source that the loop is real, and label it as feedback"))

    for tb in scene.texts:
        need = text_block_height(tb.text, tb.w, tb.font_size)
        if need > tb.h + 0.05:
            out.append(_f("C003c", "warn", tb.id,
                          f"text needs ~{need:.1f}mm but box is {tb.h:.1f}mm",
                          "grow the box or shorten the text"))
        if tb.x < 0 or tb.y < 0 or tb.x + tb.w > scene.w or tb.y + tb.h > scene.h:
            out.append(_f("C001b", "error", tb.id, "text box outside the canvas", "move it inside"))

    for c in scene.charts:
        out.extend(lint_chart(c))

    # C014: legends and text boxes must not sit on top of drawn content
    blocks: List[Tuple[str, Tuple[float, float, float, float]]] = []
    for n in scene.nodes:
        if n.role != "group":
            blocks.append((n.id, (n.x, n.y, n.w, n.h)))
    for c in scene.charts:
        blocks.append((c.id, (c.x, c.y, c.w, c.h)))
    for tb in scene.texts:
        blocks.append((tb.id, (tb.x, tb.y, tb.w, tb.h)))
    for lg in scene.legends:
        lw = max([estimate_text_width(i.get("text", ""), 6.8) for i in lg.items] + [0]) + 22.0
        lh = 6.8 * 0.3528 * 1.9 * (len(lg.items) + (1 if lg.title else 0)) + 2.0
        for other_id, rect in blocks:
            if _rects_overlap((lg.x - 1, lg.y - 1, lw, lh), rect):
                out.append(_f("C014", "error", f"{lg.id}/{other_id}",
                              "legend overlaps drawn content",
                              "move the legend to a free corner"))
    return out


def _has_cycle(adj: Dict[str, List[str]]) -> bool:
    WHITE, GREY, BLACK = 0, 1, 2
    color: Dict[str, int] = {}

    def visit(u: str) -> bool:
        color[u] = GREY
        for v in adj.get(u, []):
            if color.get(v, WHITE) == GREY:
                return True
            if color.get(v, WHITE) == WHITE and visit(v):
                return True
        color[u] = BLACK
        return False

    return any(color.get(u, WHITE) == WHITE and visit(u) for u in list(adj))


# --------------------------------------------------------------------- chart
def lint_chart(ch: Chart) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    ncat = len(ch.categories)
    for s in ch.series:
        if ncat and len(s.values) != ncat:
            out.append(_f("D001", "error", ch.id,
                          f"series {s.name!r} has {len(s.values)} values for {ncat} categories",
                          "align values with categories or set the categories from the data"))
        if s.errors and len(s.errors) != len(s.values):
            out.append(_f("D002", "error", ch.id,
                          f"series {s.name!r} has {len(s.errors)} error bars for "
                          f"{len(s.values)} values", "match them or drop the error bars"))
        if not s.column:
            out.append(_f("D005", "warn", ch.id,
                          f"series {s.name!r} is not bound to a source column",
                          "record the column name so the plot can be re-derived"))
        if not s.prov:
            out.append(_f("D006", "warn", ch.id, f"series {s.name!r} has no provenance",
                          "cite the table column it came from"))
    if ch.chart_type in ("bar", "grouped_bar", "line", "scatter", "box"):
        if not ch.y_title:
            out.append(_f("D003", "error", ch.id, "y axis has no title (and no unit)",
                          "set '<quantity> (<unit>)' from the source column header"))
        if not ch.x_title:
            out.append(_f("D004", "warn", ch.id, "x axis has no title",
                          "name the grouping variable"))
    if ch.chart_type == "heatmap" and not ch.matrix:
        out.append(_f("D007", "error", ch.id, "heatmap without a matrix", "supply the matrix"))
    if ch.chart_type == "heatmap" and ch.matrix:
        widths = {len(r) for r in ch.matrix}
        if len(widths) > 1:
            out.append(_f("D008", "error", ch.id, f"ragged heatmap rows: {sorted(widths)}",
                          "pad or trim rows"))
    if ch.show_legend and len(ch.series) < 2 and ch.chart_type in ("grouped_bar", "line"):
        out.append(_f("D009", "info", ch.id, "single series with a legend",
                      "legends are noise for one series"))
    return out


# ---------------------------------------------------------------------- deck
def lint_deck(deck: Any, max_slides: Optional[int] = None) -> List[Dict[str, str]]:
    """``deck`` is a list of slide dicts: id, title, body[], notes, evidence[], layout."""
    out: List[Dict[str, str]] = []
    if max_slides and len(deck) > max_slides:
        out.append(_f("E006", "error", "deck",
                      f"{len(deck)} slides exceeds the fixed count {max_slides}",
                      "merge or drop slides"))
    for s in deck:
        sid = s.get("id", "?")
        if not str(s.get("title", "")).strip():
            out.append(_f("E002", "error", sid, "slide has no title", "give it a claim title"))
        if not s.get("evidence"):
            out.append(_f("E003", "error", sid,
                          "slide carries no evidence locator",
                          "map the page to a paper figure/table/sentence"))
        if not str(s.get("notes", "")).strip():
            out.append(_f("E004", "warn", sid, "no speaker notes",
                          "notes should say what to say, not repeat the slide"))
        for b in s.get("body", []):
            if len(str(b)) > 180:
                out.append(_f("E001", "warn", sid,
                              f"bullet of {len(str(b))} chars will overflow a narrow box",
                              "split it or move detail into the notes"))
    return out


# ------------------------------------------------------------------- fonts
def available_fonts() -> List[str]:
    try:
        if shutil.which("fc-list"):
            res = subprocess.run(["fc-list", "--format", "%{family[0]}\n"],
                                 capture_output=True, text=True, timeout=20)
            return sorted({ln.strip() for ln in res.stdout.splitlines() if ln.strip()})
    except Exception:
        pass
    try:
        from matplotlib import font_manager  # type: ignore
        return sorted({f.name for f in font_manager.fontManager.ttflist})
    except Exception:
        return []


def has_cjk_font(fonts: Optional[Sequence[str]] = None) -> Tuple[bool, str]:
    fonts = list(fonts if fonts is not None else available_fonts())
    if not fonts:
        return False, "font list unavailable"
    want = ("noto sans cjk", "source han", "simhei", "simsun", "microhei", "wqy",
            "droid sans fallback", "arial unicode", "pingfang", "heiti", "songti")
    for f in fonts:
        low = f.lower()
        if any(w in low for w in want):
            return True, f
    return False, "no CJK-capable family found"


def lint_text_fonts(scene: Scene) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    cjk_texts = [n.label + n.sublabel for n in scene.nodes] + [t.text for t in scene.texts]
    if any(any(ord(c) > 0x2E80 for c in t) for t in cjk_texts):
        ok, detail = has_cjk_font()
        if not ok:
            out.append(_f("C010", "warn", "fonts",
                          f"CJK text present but {detail}",
                          "export latin-only labels, or install Noto Sans CJK in the runtime"))
    return out


# ------------------------------------------------------------------ reporting
def summarize(findings: Sequence[Dict[str, str]]) -> Dict[str, Any]:
    sev = {"error": 0, "warn": 0, "info": 0}
    for f in findings:
        sev[f["severity"]] = sev.get(f["severity"], 0) + 1
    return {"total": len(findings), "by_severity": sev,
            "ok": sev["error"] == 0, "findings": list(findings)}


def apply_autofixes(scene: Scene, findings: Sequence[Dict[str, str]]) -> List[str]:
    """Deterministic repairs only — no cosmetic guessing.

    Currently: grow nodes whose label overflows, and widen colliding pairs along the
    dominant axis.  Everything else is reported for the agent/user to decide.
    """
    applied: List[str] = []
    by_node: Dict[str, List[Dict[str, str]]] = {}
    for f in findings:
        if "/" in f["where"]:
            continue
        by_node.setdefault(f["where"], []).append(f)
    for n in scene.nodes:
        probs = {p["code"] for p in by_node.get(n.id, [])}
        if "C003" in probs:
            inner_w = max(n.w - 2 * MIN_NODE_PAD_MM, 2.0)
            fs = n.style.resolved(n.role).font_size
            need = text_block_height(n.label, inner_w, fs)
            if n.sublabel:
                need += text_block_height(n.sublabel, inner_w, max(fs - 1.2, 5.4))
            n.h = min(max(n.h, need + 1.4), scene.h - n.y - 0.5)
            applied.append(f"{n.id}: height -> {n.h:.1f}mm")
    for f in findings:
        if f["code"] != "C002" or "/" not in f["where"]:
            continue
        a_id, b_id = f["where"].split("/", 1)
        a, b = scene.by_id(a_id), scene.by_id(b_id)
        dx = abs((a.x + a.w / 2) - (b.x + b.w / 2))
        dy = abs((a.y + a.h / 2) - (b.y + b.h / 2))
        if dy <= dx and a.x != b.x:
            b.x = (a.x + a.w + 3.0) if b.x > a.x else (a.x - b.w - 3.0)
            applied.append(f"{b.id}: x -> {b.x:.1f}mm")
        elif dy > dx and a.y != b.y:
            b.y = (a.y + a.h + 3.0) if b.y > a.y else (a.y - b.h - 3.0)
            applied.append(f"{b.id}: y -> {b.y:.1f}mm")
    return applied

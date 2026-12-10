"""Deterministic layout helpers.

Hand-placing a mechanism figure is where agents usually produce overlapping boxes and
arrows that loop back through the middle of the canvas.  These helpers remove the
arithmetic: you describe *structure* (which stage contains which entities) and the
geometry follows a fixed, repeatable rule.

All coordinates are millimetres in the Scene canvas.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .ir import (Chart, Edge, Legend, Node, RELATION_KINDS, Scene, TextBox,
                 estimate_text_width, route_manhattan, text_block_height, wrap_text)


def fit_node(node: Node, pad_mm: float = 2.0, min_w: float = 0.0,
             max_w: float = 0.0, line_spacing: float = 1.22) -> Node:
    """Size a node to its label (never shrinks below what the caller set)."""
    fs = node.style.resolved(node.role).font_size
    sub_fs = max(fs - 1.2, 5.4)
    # width first: keep one-line labels one line when they fit
    widest = max([estimate_text_width(node.label, fs)] +
                 ([estimate_text_width(node.sublabel, sub_fs)] if node.sublabel else [0.0]))
    needed_w = widest + 2 * pad_mm
    if max_w:
        needed_w = min(needed_w, max_w)
    node.w = max(node.w, needed_w, min_w)
    inner = node.w - 2 * pad_mm
    h = text_block_height(node.label, inner, fs, line_spacing)
    if node.sublabel:
        h += text_block_height(node.sublabel, inner, sub_fs, line_spacing)
    node.h = max(node.h, h + 1.2)
    return node


def stack(scene: Scene, ids: Sequence[str], start: Tuple[float, float],
          axis: str = "y", gap: float = 4.0, align: str = "start") -> None:
    """Place ``ids`` in a row (axis='x') or column (axis='y'), in order."""
    x, y = start
    for nid in ids:
        n = scene.by_id(nid)
        n.x, n.y = x, y
        if axis == "y":
            y += n.h + gap
        else:
            x += n.w + gap
    if align == "center" and axis == "y":
        pass


def column_layout(scene: Scene, stages: Sequence[Sequence[str]], x0: float, y0: float,
                  col_gap: float = 12.0, row_gap: float = 4.0,
                  center_y: Optional[float] = None) -> Dict[str, Tuple[float, float]]:
    """Layered (left-to-right stages) placement — the standard mechanism-figure grammar.

    Each stage is a column; nodes keep their own size; columns are vertically centred on
    ``center_y``.  Returns the placement so edges can be routed with the same numbers.
    """
    placed: Dict[str, Tuple[float, float]] = {}
    x = x0
    for stage in stages:
        col_h = sum(scene.by_id(n).h for n in stage) + row_gap * max(len(stage) - 1, 0)
        y = (center_y - col_h / 2.0) if center_y is not None else y0
        col_w = max(scene.by_id(n).w for n in stage) if stage else 0.0
        for nid in stage:
            n = scene.by_id(nid)
            n.x = x + (col_w - n.w) / 2.0
            n.y = y
            placed[nid] = (n.x, n.y)
            y += n.h + row_gap
        x += col_w + col_gap
    return placed


def grid(scene: Scene, ids: Sequence[str], x0: float, y0: float, cols: int,
         gap_x: float = 6.0, gap_y: float = 5.0) -> None:
    col_w = max(scene.by_id(i).w for i in ids) if ids else 0.0
    row_h = max(scene.by_id(i).h for i in ids) if ids else 0.0
    for k, nid in enumerate(ids):
        r, c = divmod(k, cols)
        n = scene.by_id(nid)
        n.x = x0 + c * (col_w + gap_x) + (col_w - n.w) / 2.0
        n.y = y0 + r * (row_h + gap_y)


def free_rect(scene: Scene, w: float, h: float, margin: float = 2.0,
              scan: float = 2.0) -> Tuple[float, float]:
    """Top-left of the first free rectangle big enough (scan top-to-bottom, left-to-right)."""
    occupied = [(n.x - margin, n.y - margin, n.w + 2 * margin, n.h + 2 * margin)
                for n in scene.nodes if n.role != "group"]
    occupied += [(c.x, c.y, c.w, c.h) for c in scene.charts]
    y = 0.0
    while y + h <= scene.h:
        x = 0.0
        while x + w <= scene.w:
            clash = any(not (x + w <= ox or ox + ow <= x or y + h <= oy or oy + oh <= y)
                        for ox, oy, ow, oh in occupied)
            if not clash:
                return x, y
            x += scan
        y += scan
    return max(scene.w - w, 0.0), max(scene.h - h, 0.0)


def auto_legend(scene: Scene, kinds: Optional[Iterable[str]] = None,
                title: str = "", position: str = "bottom-left",
                labels: Optional[Dict[str, str]] = None) -> Optional[Legend]:
    """Build a legend from the relation kinds actually present (no hand-written list).

    The corner is *chosen*, not assumed: the requested position is tried first, then the
    remaining corners, then the first free rectangle, so a legend never lands on top of a
    node or a data panel.
    """
    kinds = list(kinds) if kinds is not None else sorted({e.kind for e in scene.edges})
    if not kinds:
        return None
    items = [{"kind": k, "text": (labels or {}).get(k, RELATION_KINDS[k]["label"])}
             for k in kinds]
    lg = Legend(id="legend-1", title=title or "Relations", items=items)
    place_legend(scene, lg, position)
    scene.legends.append(lg)
    return lg


def place_legend(scene: Scene, lg: Legend, position: str = "bottom-left") -> Legend:
    """Put an existing legend in the first corner/space that is actually free."""
    w, h = _legend_size(lg.items, lg.title)
    occupied = [(n.x, n.y, n.w, n.h) for n in scene.nodes if n.role != "group"]
    occupied += [(c.x, c.y, c.w, c.h) for c in scene.charts]
    occupied += [(p["x"], p["y"], p["w"], p["h"]) for p in scene.panels]
    occupied += [(t.x, t.y, t.w, t.h) for t in scene.texts]
    occupied += [(o.x, o.y, *_legend_size(o.items, o.title)) for o in scene.legends
                 if o is not lg]

    order = [position] + [p for p in ("bottom-left", "bottom-right", "top-right",
                                      "top-left") if p != position]
    for pos in order:
        x, y = _corner(pos, scene, w, h)
        if not _hits((x - 1, y - 1, w, h), occupied):
            lg.x, lg.y = x, y
            return lg
    lg.x, lg.y = free_rect(scene, w, h)
    return lg


def _legend_size(items: Sequence[Dict[str, str]], title: str) -> Tuple[float, float]:
    fs = 6.8
    lh = fs * 0.3528 * 1.9
    w = max([estimate_text_width(i.get("text", ""), fs) for i in items] + [0]) + 22.0
    h = lh * (len(items) + (1 if title else 0)) + 2.0
    return w, h


def _corner(pos: str, scene: Scene, w: float, h: float) -> Tuple[float, float]:
    if pos == "bottom-left":
        return 3.0, scene.h - h - 2.0
    if pos == "bottom-right":
        return scene.w - w - 3.0, scene.h - h - 2.0
    if pos == "top-right":
        return scene.w - w - 3.0, 2.0
    return 3.0, 2.0


def _hits(rect: Tuple[float, float, float, float],
          others: Sequence[Tuple[float, float, float, float]]) -> bool:
    x, y, w, h = rect
    for ox, oy, ow, oh in others:
        if not (x + w <= ox or ox + ow <= x or y + h <= oy or oy + oh <= y):
            return True
    return False


def add_stage_label(scene: Scene, x: float, y: float, text: str, width: float = 40.0,
                    prov: Optional[Sequence[str]] = None) -> TextBox:
    tb = TextBox(id=f"stage-{len(scene.texts) + 1}", x=x, y=y, w=width, h=4.0,
                 text=text, kind="panel-label", font_size=7.2, bold=True,
                 align="center", layer="layer-annotations", prov=list(prov or []))
    scene.texts.append(tb)
    return tb


def add_panel(scene: Scene, pid: str, label: str, x: float, y: float, w: float, h: float,
              label_at: str = "top-left") -> None:
    scene.panels.append({"id": pid, "x": x, "y": y, "w": w, "h": h, "label": label})
    tb = TextBox(id=f"{pid}-label", x=x + 1.0, y=y + 0.6, w=12.0, h=4.0, text=label,
                 kind="panel-label", font_size=8.0, bold=True, align="left")
    scene.texts.append(tb)


def route_avoid(scene: Scene, gutter: Optional[float] = None) -> int:
    """Add waypoints to existing edges whose path would cut through an unrelated node.

    The detour goes through a *free horizontal channel*: the y bands occupied by boxes
    between the two endpoints are collected, and the largest gap nearest the midpoint is
    used.  That is what a draughtsman does by hand, and it keeps the line from crossing a
    box it merely passes by.
    """
    nmap = scene.node_map()
    others = [n for n in scene.nodes if n.role != "group"]
    moved = 0
    for e in scene.edges:
        if e.via:
            continue
        a, b = nmap[e.frm], nmap[e.to]
        p0, p1 = a.anchor(e.frm_side or "center"), b.anchor(e.to_side or "center")
        if not _path_hits_node(route_manhattan(p0, p1), others, {a.id, b.id}):
            continue
        x_lo, x_hi = min(p0[0], p1[0]), max(p0[0], p1[0])
        chan = _channel_y(scene, x_lo, x_hi, others, (p0[1] + p1[1]) / 2.0)
        if chan is None:
            continue
        e.via = [(p0[0], chan), (p1[0], chan)]
        moved += 1
    return moved


def _channel_y(scene: Scene, x_lo: float, x_hi: float, nodes: Sequence[Node],
               prefer: float) -> Optional[float]:
    """A y where a horizontal run from x_lo to x_hi crosses no node interior."""
    bands = sorted((n.y - 1.5, n.y + n.h + 1.5) for n in nodes
                   if not (n.x + n.w <= x_lo or n.x >= x_hi))
    gaps: List[Tuple[float, float]] = []
    prev = 0.0
    for lo, hi in bands:
        if lo > prev:
            gaps.append((prev, lo))
        prev = max(prev, hi)
    if scene.h > prev:
        gaps.append((prev, scene.h))
    if not gaps:
        return None
    # widest gap first, then closest to the requested height
    gaps.sort(key=lambda g: (-(g[1] - g[0]), abs((g[0] + g[1]) / 2.0 - prefer)))
    lo, hi = gaps[0]
    return round(min(max(prefer, lo + 1.0), hi - 1.0), 2)


def connect(scene: Scene, edges: Sequence[Edge], gutter: Optional[float] = None) -> None:
    """Route edges, inserting a waypoint when the straight path hits an unrelated node.

    Cheap and deterministic: for each edge whose manhattan path passes through a third
    node, push the middle segment into the largest gutter between columns.
    """
    nmap = scene.node_map()
    others = [n for n in scene.nodes if n.role != "group"]
    for e in edges:
        if e.via:
            continue
        a, b = nmap[e.frm], nmap[e.to]
        p0, p1 = a.anchor(e.frm_side or "center"), b.anchor(e.to_side or "center")
        path = route_manhattan(p0, p1)
        if _path_hits_node(path, others, {a.id, b.id}):
            if gutter is not None:
                mid = gutter
            else:
                mid = (a.x + a.w + b.x) / 2.0 if b.x > a.x + a.w else \
                      (b.x + b.w + a.x) / 2.0
            e.via = [(mid, p0[1]), (mid, p1[1])]
        scene.edges.append(e)


def _path_hits_node(path: Sequence[Tuple[float, float]], nodes: Sequence[Node],
                    skip: Iterable[str]) -> bool:
    skip = set(skip)
    for n in nodes:
        if n.id in skip:
            continue
        for i in range(len(path) - 1):
            (x1, y1), (x2, y2) = path[i], path[i + 1]
            for t in (0.2, 0.4, 0.5, 0.6, 0.8):
                x = x1 + (x2 - x1) * t
                y = y1 + (y2 - y1) * t
                if n.x + 0.5 < x < n.x + n.w - 0.5 and n.y + 0.5 < y < n.y + n.h - 0.5:
                    return True
    return False


def scale_to_fit(scene: Scene, margin: float = 3.0) -> float:
    """Shrink node geometry uniformly if anything overflows the canvas.  Returns factor."""
    minx, miny, maxx, maxy = scene.bounds()
    if maxx <= scene.w and maxy <= scene.h and minx >= 0 and miny >= 0:
        return 1.0
    avail_w, avail_h = scene.w - 2 * margin, scene.h - 2 * margin
    span_x, span_y = max(maxx - min(minx, 0), 1.0), max(maxy - min(miny, 0), 1.0)
    k = min(avail_w / span_x, avail_h / span_y, 1.0)
    for n in scene.nodes:
        n.x = margin + (n.x - min(minx, 0)) * k
        n.y = margin + (n.y - min(miny, 0)) * k
        n.w *= k
        n.h *= k
    for c in scene.charts:
        c.x = margin + (c.x - min(minx, 0)) * k
        c.y = margin + (c.y - min(miny, 0)) * k
        c.w *= k
        c.h *= k
    return k


def fit_canvas(scene: Scene, margin: float = 4.0, max_w: float = 420.0,
               max_h: float = 297.0) -> Tuple[float, float]:
    """Grow the canvas to hold the content; scale down only if that is not enough.

    Growing is preferred because shrinking geometry while keeping font sizes defeats the
    purpose: text would then overflow the boxes it fits today.  Growing keeps the 6 pt
    print floor intact, and A3 is the hard ceiling — beyond it the scene is scaled.
    """
    minx, miny, maxx, maxy = scene.bounds()
    need_w = max(scene.w, maxx + margin, abs(min(minx, 0.0)) + maxx)
    need_h = max(scene.h, maxy + margin)
    if need_w <= max_w and need_h <= max_h:
        scene.w, scene.h = round(need_w), round(need_h)
        return scene.w, scene.h
    scale_to_fit(scene, margin)
    return scene.w, scene.h

def route_feedback(scene: Scene, gap: float = 4.5) -> int:
    """Give every backward relation a loop of its own.

    Two nodes in adjacent columns with arrows both ways would otherwise share one
    4 mm segment, and the inhibition bar lands on top of the activation head — the
    figure then reads as "activation" only.  A feedback arc leaves through the
    bottom (or the top when the bottom is taken) and comes back to the target, which
    is also how a reviewer expects a negative feedback loop to look.
    """
    nmap = scene.node_map()
    routed = 0
    for e in scene.edges:
        if e.via:
            continue
        a, b = nmap.get(e.frm), nmap.get(e.to)
        if a is None or b is None:
            continue
        if b.cx >= a.cx - 1.0:          # forward or vertical: normal routing is fine
            continue
        band = scene.band_of(a) or scene.band_of(b)
        below = max(a.y + a.h, b.y + b.h) + gap
        above = min(a.y, b.y) - gap
        if band is not None and below > band["y"] + band["h"] - 1.5 and above > 1.0:
            e.frm_side, e.to_side = "top", "top"
            yy = above
        else:
            e.frm_side, e.to_side = "bottom", "bottom"
            yy = below
        e.via = [(a.cx, yy), (b.cx, yy)]
        routed += 1
    return routed

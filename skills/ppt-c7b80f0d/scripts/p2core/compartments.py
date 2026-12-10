"""Compartment bands: the anatomical scaffolding a mechanism figure is drawn on.

A pathway diagram is not a grid of boxes.  A receptor sits *in* the membrane, its
kinase cascade runs in the cytosol, the transcription factor acts in the nucleus, and
the ligand is outside the cell.  Those positions are part of the claim: draw EGFR in
the cytosol and the figure says something the paper never said.

This module places nodes into declared horizontal bands and exposes the geometry both
renderers need, so the membrane is drawn in the same place by SVG and by matplotlib.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from .ir import Node, Scene

BAND_STYLES = {"band", "membrane", "outline", "none"}


def normalize_bands(bands: Sequence[Dict[str, Any]], height: float) -> List[Dict[str, Any]]:
    """Accept bands with or without explicit y/h and fill the gaps in order."""
    out: List[Dict[str, Any]] = []
    y = 0.0
    for i, b in enumerate(bands):
        b = dict(b)
        style = str(b.get("style") or "band")
        out.append({
            "id": str(b.get("id") or f"c{i}"),
            "label": str(b.get("label") or b.get("name") or b.get("id") or ""),
            "style": style if style in BAND_STYLES else "band",
            "y": float(b.get("y", y)),
            "h": float(b.get("h", 0.0)),
            "color": str(b.get("color") or ""),
            "label_side": str(b.get("label_side") or "left"),
        })
    # any band without an explicit height shares what is left
    fixed = sum(b["h"] for b in out if b["h"] > 0)
    auto = [b for b in out if b["h"] <= 0]
    if auto:
        rest = max(height - fixed, 8.0 * len(auto))
        per = rest / len(auto)
        for b in auto:
            b["h"] = per
    # stack sequentially unless y was given explicitly
    cursor = 0.0
    for b in out:
        if "y" not in b or b["y"] is None:
            b["y"] = cursor
        cursor = b["y"] + b["h"]
    return out


def place(scene: Scene, columns: Sequence[Sequence[str]],
          pad_x: float = 8.0, col_gap: float = 10.0,
          rows_per_band: Optional[int] = None) -> int:
    """Lay the graph out inside its compartments, column by column.

    ``columns`` is the upstream-to-downstream order (one inner list per column).  A
    node's band decides its y; its column decides its x.  When two nodes share both,
    they are stacked within the band rather than drawn on top of each other.
    """
    if not scene.compartments:
        return 0
    nmap = scene.node_map()
    col_of: Dict[str, int] = {}
    for ci, col in enumerate(columns):
        for nid in col:
            col_of.setdefault(nid, ci)
    placed = 0
    # column x from the widest node in each column
    ncol = max(len(columns), 1)
    widths = [max([nmap[nid].w for nid in col if nid in nmap] or [26.0]) for col in columns]
    total_w = sum(widths) + col_gap * (ncol - 1)
    usable = max(scene.w - 2 * pad_x - total_w, 0.0)
    start = pad_x + usable / 2.0
    col_x: List[float] = []
    x = start
    for w in widths:
        col_x.append(x)
        x += w + col_gap

    buckets: Dict[Tuple[int, str], List[Node]] = {}
    for n in scene.nodes:
        ci = col_of.get(n.id, 0)
        buckets.setdefault((min(ci, ncol - 1), n.compartment or ""), []).append(n)

    for (ci, cid), nodes in buckets.items():
        band = scene.compartment(cid)
        if band is None:
            continue
        if band.get("style") == "membrane":
            # A transmembrane protein spans the bilayer by definition, so its centre
            # sits on the membrane midline and it may overhang both sides.
            for n in nodes:
                n.y = round(band["y"] + band["h"] / 2.0 - n.h / 2.0, 2)
                n.x = round(col_x[ci] + widths[ci] / 2.0 - n.w / 2.0, 2)
            placed += len(nodes)
            continue
        nodes.sort(key=lambda n: n.id)
        limit = rows_per_band or max(len(nodes), 1)
        per_row = min(len(nodes), max(limit, 1))
        rows = [nodes[i:i + per_row] for i in range(0, len(nodes), per_row)]
        avail_h = max(band["h"] - 3.0, 6.0)
        row_h = avail_h / max(len(rows), 1)
        for ri, row in enumerate(rows):
            cy = band["y"] + 1.5 + row_h * (ri + 0.5)
            cx_center = col_x[ci] + widths[ci] / 2.0
            if len(row) == 1:
                n = row[0]
                n.x = round(cx_center - n.w / 2.0, 2)
                n.y = round(cy - n.h / 2.0, 2)
            else:
                gap = max(2.0, (widths[ci] - sum(n.w for n in row)) / (len(row) - 1))
                gx = cx_center - (sum(n.w for n in row) + gap * (len(row) - 1)) / 2.0
                for n in row:
                    n.x = round(gx, 2)
                    n.y = round(cy - n.h / 2.0, 2)
                    gx += n.w + gap
            placed += len(row)
    return placed


def membrane_geometry(scene: Scene) -> List[Dict[str, Any]]:
    """The two lipid lines for every ``style=membrane`` band, in scene millimetres."""
    out: List[Dict[str, Any]] = []
    for b in scene.compartments:
        if b.get("style") != "membrane":
            continue
        cy = b["y"] + b["h"] / 2.0
        half = min(1.4, max(b["h"] * 0.18, 0.5))
        out.append({"id": b["id"], "y_top": cy - half, "y_bottom": cy + half,
                    "y": b["y"], "h": b["h"], "label": b.get("label", "")})
    return out


def audit(scene: Scene) -> List[str]:
    """Nodes that sit outside the band they claim to live in."""
    issues: List[str] = []
    for n in scene.nodes:
        if not n.compartment:
            continue
        band = scene.compartment(n.compartment)
        if band is None:
            issues.append(f"node {n.id}: unknown compartment {n.compartment!r}")
            continue
        top, bottom = band["y"], band["y"] + band["h"]
        if band.get("style") == "membrane":
            mid = (top + bottom) / 2.0
            if not (n.y < mid < n.y + n.h):
                issues.append(
                    f"node {n.id}: claimed transmembrane but does not cross the "
                    f"membrane midline y={mid:.1f} (spans {n.y:.1f}..{n.y + n.h:.1f})")
            continue
        if n.y < top - 1.0 or n.y + n.h > bottom + 1.0:
            issues.append(
                f"node {n.id}: drawn at y={n.y:.1f}..{n.y + n.h:.1f} but its "
                f"compartment {n.compartment} spans {top:.1f}..{bottom:.1f}")
    return issues


def unlabeled(scene: Scene) -> List[str]:
    """Bands whose name could not be printed, so the caption can carry it instead."""
    out: List[str] = []
    for b in scene.compartments:
        if b.get("label") and float(b.get("h", 0)) < 15.0:
            out.append(f"{b['id']} ({b['label']})")
    return out

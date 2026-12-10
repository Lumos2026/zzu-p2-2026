"""Dependency-free SVG renderer for the Scene IR.

Why SVG is the editable source
------------------------------
SVG keeps text as text, keeps every element addressable (``id`` + ``data-prov``), and
keeps layer structure as ``<g id="layer-...">``.  Open it in Illustrator / Inkscape /
InDesign and every label is still selectable and re-typable, every arrow is still a path
you can move — which is exactly what "改一个标签就要整张重画" complains about.

Geometry is written in millimetres: ``width="180mm" viewBox="0 0 180 120"`` so 1 user
unit = 1 mm, and font sizes convert as ``pt * 0.3528``.  That makes the SVG
dimensionally honest at print size instead of "whatever the pixel grid happened to be".
"""

from __future__ import annotations

import math
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .ir import (Chart, Edge, Legend, Node, RELATION_KINDS, Scene, TextBox,
                 edge_points, estimate_text_width, wrap_text)

MM_PER_PT = 0.3528
FONT_STACK = "DejaVu Sans, Arial, Helvetica, sans-serif"


def _esc(s: object) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def _num(v: float) -> str:
    return f"{v:.3f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


def _fmt(v: float) -> str:
    return ("%.2f" % v).rstrip("0").rstrip(".")


def _has_cjk(s: str) -> bool:
    return any(ord(c) > 0x2E80 for c in str(s))


def font_family_for(text: str, scene: Scene) -> str:
    return scene.cjk_font_family if _has_cjk(text) else scene.font_family


# --------------------------------------------------------------------- markers
def _marker_defs() -> str:
    parts = ['<defs>']
    for kind, spec in RELATION_KINDS.items():
        color = spec["color"]
        head = spec["head"]
        if head == "none":
            continue
        mid = f"head-{kind}"
        if head == "solid":
            parts.append(
                f'<marker id="{mid}" viewBox="0 0 10 10" refX="9.2" refY="5" '
                f'markerWidth="6" markerHeight="6" orient="auto-start-reverse" '
                f'markerUnits="strokeWidth">'
                f'<path d="M0,0.6 L9.6,5 L0,9.4 z" fill="{color}" stroke="none"/></marker>')
        elif head == "open":
            parts.append(
                f'<marker id="{mid}" viewBox="0 0 10 10" refX="9" refY="5" '
                f'markerWidth="7" markerHeight="7" orient="auto-start-reverse" '
                f'markerUnits="strokeWidth">'
                f'<path d="M0.6,1 L9,5 L0.6,9" fill="none" stroke="{color}" '
                f'stroke-width="1.6" stroke-linecap="round"/></marker>')
        elif head == "bar":     # inhibition: blunt T-bar
            parts.append(
                f'<marker id="{mid}" viewBox="0 0 10 10" refX="8.6" refY="5" '
                f'markerWidth="7" markerHeight="7" orient="auto-start-reverse" '
                f'markerUnits="strokeWidth">'
                f'<path d="M8.6,0.4 L8.6,9.6" fill="none" stroke="{color}" '
                f'stroke-width="2.2" stroke-linecap="butt"/></marker>')
    parts.append('<marker id="dot" viewBox="0 0 6 6" refX="3" refY="3" markerWidth="4" '
                 'markerHeight="4" orient="auto"><circle cx="3" cy="3" r="2.2" '
                 'fill="context-stroke"/></marker>')
    parts.append('</defs>')
    return "".join(parts)


# ------------------------------------------------------------------- primitives
def _shape_el(node: Node) -> str:
    """Return a complete SVG element for the node outline (geometry only)."""
    x, y, w, h = node.x, node.y, node.w, node.h
    if node.shape == "ellipse":
        return (f'<ellipse cx="{_num(x + w / 2)}" cy="{_num(y + h / 2)}" '
                f'rx="{_num(w / 2)}" ry="{_num(h / 2)}"')
    if node.shape == "diamond":
        return (f'<path d="M{_num(x + w / 2)},{_num(y)} L{_num(x + w)},{_num(y + h / 2)} '
                f'L{_num(x + w / 2)},{_num(y + h)} L{_num(x)},{_num(y + h / 2)} Z"')
    if node.shape == "hexagon":
        k = w * 0.22
        return (f'<path d="M{_num(x + k)},{_num(y)} L{_num(x + w - k)},{_num(y)} '
                f'L{_num(x + w)},{_num(y + h / 2)} L{_num(x + w - k)},{_num(y + h)} '
                f'L{_num(x + k)},{_num(y + h)} L{_num(x)},{_num(y + h / 2)} Z"')
    if node.shape in ("rect", "note"):
        r = 0.0
    elif node.shape == "pill":
        r = h / 2.0
    else:
        r = min(w, h) * 0.16
    if r <= 0.01:
        return (f'<rect x="{_num(x)}" y="{_num(y)}" width="{_num(w)}" '
                f'height="{_num(h)}"')
    return (f'<rect x="{_num(x)}" y="{_num(y)}" width="{_num(w)}" height="{_num(h)}" '
            f'rx="{_num(r)}" ry="{_num(r)}"')


def _text_block(cx: float, top: float, lines: Sequence[str], fs_pt: float,
                fill: str, family: str, bold: bool, anchor: str = "middle") -> str:
    fs = fs_pt * MM_PER_PT
    lh = fs * 1.22
    out = []
    for i, line in enumerate(lines):
        y = top + fs * 0.86 + i * lh
        weight = ' font-weight="600"' if bold else ""
        out.append(f'<text x="{_num(cx)}" y="{_num(y)}" font-family="{_esc(family)}" '
                   f'font-size="{_num(fs)}" fill="{fill}" text-anchor="{anchor}"'
                   f'{weight} xml:space="preserve">{_esc(line)}</text>')
    return "".join(out)


def node_svg(node: Node, scene: Scene) -> str:
    st = node.style.resolved(node.role)
    fill = st.fill if st.fill != "none" else "none"
    stroke_attr = (f'stroke="{st.stroke}" stroke-width="{_num(st.stroke_width)}"'
                   if st.stroke and st.stroke != "none" else 'stroke="none"')
    dash = f' stroke-dasharray="{st.dash}"' if st.dash else ""
    prov = " ".join(node.prov)
    head = (f'<g id="{_esc(node.id)}" data-kind="node" data-role="{node.role}" '
            f'data-prov="{_esc(prov)}">'
            f'<title>{_esc(node.label or node.id)}'
            f'{(" | " + _esc(node.sublabel)) if node.sublabel else ""}</title>')
    body = _shape_el(node)
    el = f'{body} fill="{fill}" {stroke_attr}{dash}/>'

    fs = st.font_size
    inner_w = max(node.w - 3.2, 4.0)
    lines: List[str] = []
    if node.label:
        lines += wrap_text(node.label, inner_w, fs)
    sub_fs = max(fs - 1.2, 5.4)
    sub_lines: List[str] = []
    if node.sublabel:
        sub_lines = wrap_text(node.sublabel, inner_w, sub_fs)

    total_h = (len(lines) * fs + len(sub_lines) * sub_fs) * MM_PER_PT * 1.22
    top = node.y + (node.h - total_h) / 2.0 - fs * MM_PER_PT * 0.12
    family = font_family_for(node.label + node.sublabel, scene)
    anchor = {"center": "middle", "left": "start", "right": "end"}[st.align]
    x = {"center": node.cx, "left": node.x + 1.6, "right": node.x + node.w - 1.6}[st.align]
    txt = _text_block(x, top, lines, fs, st.text, family, st.bold, anchor)
    if sub_lines:
        txt += _text_block(x, top + len(lines) * fs * MM_PER_PT * 1.22, sub_lines,
                           sub_fs, st.text, family, False, anchor)
    return head + el + txt + "</g>"


# ----------------------------------------------------------------------- edges
def edge_svg(edge: Edge, scene: Scene, index: int, parallel_offset: float = 0.0) -> str:
    spec = edge.spec()
    pts = edge_points(scene, edge, parallel_offset)
    d = "M" + " L".join(f"{_fmt(x)},{_fmt(y)}" for x, y in pts)
    dash = f' stroke-dasharray="{spec["dash"]}"' if spec["dash"] else ""
    head = spec["head"]
    marker = f' marker-end="url(#head-{edge.kind})"' if head != "none" else ""
    color = (edge.style.stroke if edge.style and edge.style.stroke else spec["color"])
    width = (edge.style.stroke_width if edge.style else 0.5)
    prov = " ".join(edge.prov)
    label_svg = ""
    if edge.label:
        mx, my = _midpoint(pts)
        fs_pt = edge.style.font_size if edge.style else 6.6
        fam = font_family_for(edge.label, scene)
        lines = wrap_text(edge.label, 30.0, fs_pt)
        label_svg = _text_block(mx, my - (len(lines) * fs_pt * MM_PER_PT) / 2.0,
                                lines, fs_pt, "#333333", fam, False, "middle")
    return (f'<g id="{_esc(edge.id)}" data-kind="edge" data-relation="{edge.kind}" '
            f'data-prov="{_esc(prov)}">'
            f'<title>{_esc(edge.label or spec["label"])}'
            f' ({_esc(edge.frm)} -&gt; {_esc(edge.to)})</title>'
            f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{_num(width)}" '
            f'stroke-linecap="round" stroke-linejoin="round"{dash}{marker}/>'
            f'{label_svg}</g>')


def _midpoint(pts: Sequence[Tuple[float, float]]) -> Tuple[float, float]:
    total = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
    if total == 0:
        return pts[0]
    acc = 0.0
    for i in range(len(pts) - 1):
        seg = math.dist(pts[i], pts[i + 1])
        if acc + seg >= total / 2.0:
            t = (total / 2.0 - acc) / seg if seg else 0.0
            (x1, y1), (x2, y2) = pts[i], pts[i + 1]
            return (x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
        acc += seg
    return pts[-1]


# ---------------------------------------------------------------------- legend
def legend_svg(leg: Legend, scene: Scene) -> str:
    fs = 6.8
    row_h = fs * MM_PER_PT * 1.9
    width = 0.0
    for item in leg.items:
        width = max(width, estimate_text_width(item.get("text", ""), fs) + 12.0)
    width = max(width, estimate_text_width(leg.title, fs + 0.6) if leg.title else 0) + 2
    height = row_h * (len(leg.items) + (1 if leg.title else 0)) + 1.5
    out = [f'<g id="{_esc(leg.id)}" data-kind="legend" data-prov="{_esc(" ".join(leg.prov))}">',
           f'<title>{_esc(leg.title or leg.id)}</title>']
    y = leg.y
    if leg.title:
        out.append(f'<text x="{_num(leg.x)}" y="{_num(y + fs * MM_PER_PT * 0.9)}" '
                   f'font-family="{_esc(font_family_for(leg.title, scene))}" '
                   f'font-size="{_num((fs + 0.6) * MM_PER_PT)}" fill="#222222" '
                   f'font-weight="600">{_esc(leg.title)}</text>')
        y += row_h
    for item in leg.items:
        kind = item.get("kind", "")
        text = item.get("text", "")
        color = item.get("color") or RELATION_KINDS.get(kind, {}).get("color", "#333333")
        head = RELATION_KINDS.get(kind, {}).get("head", "none") if kind else "none"
        marker = f' marker-end="url(#head-{kind})"' if head != "none" else ""
        cy = y + row_h / 2.0
        out.append(f'<path d="M{_num(leg.x + 1)},{_num(cy)} L{_num(leg.x + 8)},{_num(cy)}" '
                   f'fill="none" stroke="{color}" stroke-width="0.5"{marker}/>')
        out.append(f'<text x="{_num(leg.x + 9.5)}" y="{_num(cy + fs * MM_PER_PT * 0.36)}" '
                   f'font-family="{_esc(font_family_for(text, scene))}" '
                   f'font-size="{_num(fs * MM_PER_PT)}" fill="#333333">{_esc(text)}</text>')
        y += row_h
    out.append(f'<rect x="{_num(leg.x - 1)}" y="{_num(leg.y - 1)}" width="{_num(width)}" '
               f'height="{_num(height)}" fill="none" stroke="#DDDDDD" stroke-width="0.2"/>')
    out.append("</g>")
    return "".join(out)


# ------------------------------------------------------------------------ text
def text_svg(tb: TextBox, scene: Scene) -> str:
    fam = font_family_for(tb.text, scene)
    lines = wrap_text(tb.text, tb.w, tb.font_size)
    anchor = {"left": "start", "center": "middle", "right": "end"}[tb.align]
    x = {"left": tb.x, "center": tb.x + tb.w / 2.0, "right": tb.x + tb.w}[tb.align]
    body = _text_block(x, tb.y, lines, tb.font_size, "#111111", fam, tb.bold, anchor)
    return (f'<g id="{_esc(tb.id)}" data-kind="text" data-role="{tb.kind}" '
            f'data-prov="{_esc(" ".join(tb.prov))}"><title>{_esc(tb.text[:60])}</title>'
            f'{body}</g>')


# ----------------------------------------------------------------------- chart
def chart_svg(ch: Chart, scene: Scene) -> str:
    """Minimal but honest chart in SVG: axes, ticks, bars/lines/points, labels."""
    fs = 6.4
    out = [f'<g id="{_esc(ch.id)}" data-kind="chart" data-type="{ch.chart_type}" '
           f'data-prov="{_esc(" ".join(ch.prov))}"><title>{_esc(ch.title or ch.id)}</title>']
    pad_l = 21.0 if ch.y_title else 15.0
    pad_b, pad_t, pad_r = 12.0, (7.0 if ch.title else 2.0), 2.0
    px, py = ch.x + pad_l, ch.y + pad_t
    pw, ph = max(ch.w - pad_l - pad_r, 8.0), max(ch.h - pad_t - pad_b, 8.0)

    if ch.chart_type == "heatmap" and ch.matrix:
        rows, cols = len(ch.matrix), len(ch.matrix[0])
        vals = [v for r in ch.matrix for v in r]
        vmin, vmax = min(vals), max(vals)
        cw, chh = pw / max(cols, 1), ph / max(rows, 1)
        for r in range(rows):
            for c in range(cols):
                v = ch.matrix[r][c]
                t = 0.0 if vmax == vmin else (v - vmin) / (vmax - vmin)
                out.append(f'<rect x="{_num(px + c * cw)}" y="{_num(py + r * chh)}" '
                           f'width="{_num(cw)}" height="{_num(chh)}" '
                           f'fill="{_heat(t)}" stroke="none"/>')
        out.append("</g>")
        return "".join(out)

    vals = [v for s in ch.series for v in s.values] or [0.0, 1.0]
    errs = [e for s in ch.series for e in s.errors]
    vmin, vmax = min(vals + [0.0] if min(vals) >= 0 else vals), max(vals)
    span = (vmax - vmin) or 1.0
    steps = 4
    for i in range(steps + 1):
        y = py + ph - ph * i / steps
        val = vmin + span * i / steps
        out.append(f'<line x1="{_num(px)}" y1="{_num(y)}" x2="{_num(px + pw)}" y2="{_num(y)}" '
                   f'stroke="#E3E3E3" stroke-width="0.2"/>')
        out.append(f'<text x="{_num(px - 1.2)}" y="{_num(y + fs * MM_PER_PT * 0.35)}" '
                   f'font-family="{FONT_STACK}" font-size="{_num(fs * MM_PER_PT)}" '
                   f'fill="#333333" text-anchor="end">{_esc(_tick(val))}</text>')
    out.append(f'<line x1="{_num(px)}" y1="{_num(py)}" x2="{_num(px)}" y2="{_num(py + ph)}" '
               f'stroke="#333333" stroke-width="0.35"/>')
    out.append(f'<line x1="{_num(px)}" y1="{_num(py + ph)}" x2="{_num(px + pw)}" '
               f'y2="{_num(py + ph)}" stroke="#333333" stroke-width="0.35"/>')

    ncat = max(len(ch.categories), 1)
    slot = pw / ncat
    palette = ["#4C78A8", "#F58518", "#54A24B", "#B279A2", "#E45756", "#72B7B2"]
    def yscale(v: float) -> float:
        return py + ph - (v - vmin) / span * ph

    if ch.chart_type in ("bar", "grouped_bar"):
        ns = max(len(ch.series), 1)
        bw = slot * 0.8 / ns
        for si, s in enumerate(ch.series):
            for ci, v in enumerate(s.values[:ncat]):
                x = px + ci * slot + slot * 0.1 + si * bw
                y = yscale(v)
                out.append(f'<rect x="{_num(x)}" y="{_num(min(y, yscale(0)))}" '
                           f'width="{_num(bw * 0.92)}" height="{_num(abs(yscale(0) - y))}" '
                           f'fill="{palette[si % len(palette)]}" stroke="none"/>')
                if s.errors and ci < len(s.errors):
                    e = s.errors[ci]
                    out.append(f'<line x1="{_num(x + bw * 0.46)}" y1="{_num(yscale(v - e))}" '
                               f'x2="{_num(x + bw * 0.46)}" y2="{_num(yscale(v + e))}" '
                               f'stroke="#222222" stroke-width="0.3"/>')
    else:
        for si, s in enumerate(ch.series):
            pts = [(px + slot * (i + 0.5), yscale(v)) for i, v in enumerate(s.values[:ncat])]
            if ch.chart_type == "line":
                d = "M" + " L".join(f"{_fmt(x)},{_fmt(y)}" for x, y in pts)
                out.append(f'<path d="{d}" fill="none" stroke="{palette[si % len(palette)]}" '
                           f'stroke-width="0.6"/>')
            for i, (x, y) in enumerate(pts):
                r = 0.9
                out.append(f'<circle cx="{_num(x)}" cy="{_num(y)}" r="{r}" '
                           f'fill="{palette[si % len(palette)]}" stroke="none"/>')
                if s.errors and i < len(s.errors):
                    e = s.errors[i]
                    out.append(f'<line x1="{_num(x)}" y1="{_num(yscale(s.values[i] - e))}" '
                               f'x2="{_num(x)}" y2="{_num(yscale(s.values[i] + e))}" '
                               f'stroke="#222222" stroke-width="0.3"/>')

    for ci, cat in enumerate(ch.categories[:ncat]):
        x = px + slot * (ci + 0.5)
        lines = wrap_text(str(cat), slot * 1.1, fs)
        for li, line in enumerate(lines[:2]):
            out.append(f'<text x="{_num(x)}" y="{_num(py + ph + fs * MM_PER_PT * (1.2 + li * 1.1))}" '
                       f'font-family="{_esc(font_family_for(line, scene))}" '
                       f'font-size="{_num(fs * MM_PER_PT)}" fill="#333333" '
                       f'text-anchor="middle">{_esc(line)}</text>')

    if ch.x_title:
        out.append(f'<text x="{_num(px + pw / 2)}" y="{_num(ch.y + ch.h - 1.2)}" '
                   f'font-family="{_esc(font_family_for(ch.x_title, scene))}" '
                   f'font-size="{_num((fs + 0.4) * MM_PER_PT)}" fill="#111111" '
                   f'text-anchor="middle">{_esc(ch.x_title)}</text>')
    if ch.y_title:
        cy = py + ph / 2.0
        out.append(f'<g transform="translate({_num(ch.x + 3.4)},{_num(cy)}) rotate(-90)">'
                   f'<text x="0" y="0" font-family="{_esc(font_family_for(ch.y_title, scene))}" '
                   f'font-size="{_num((fs + 0.4) * MM_PER_PT)}" fill="#111111" '
                   f'text-anchor="middle">{_esc(ch.y_title)}</text></g>')
    if ch.title:
        out.append(f'<text x="{_num(ch.x)}" y="{_num(ch.y + 3.6)}" '
                   f'font-family="{_esc(font_family_for(ch.title, scene))}" '
                   f'font-size="{_num((fs + 0.8) * MM_PER_PT)}" fill="#111111" '
                   f'font-weight="600">{_esc(ch.title)}</text>')
    if ch.show_legend and len(ch.series) > 1:
        lx = px + pw - min(40.0, pw * 0.5)
        ly = py + 1.0
        for si, s in enumerate(ch.series):
            out.append(f'<rect x="{_num(lx)}" y="{_num(ly + si * fs * MM_PER_PT * 1.5)}" '
                       f'width="2.6" height="2.6" fill="{palette[si % len(palette)]}"/>')
            out.append(f'<text x="{_num(lx + 3.4)}" '
                       f'y="{_num(ly + si * fs * MM_PER_PT * 1.5 + 2.2)}" '
                       f'font-family="{_esc(font_family_for(s.name, scene))}" '
                       f'font-size="{_num(fs * MM_PER_PT)}" fill="#333333">{_esc(s.name)}</text>')
    out.append("</g>")
    return "".join(out)


def _tick(v: float) -> str:
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    if abs(v) >= 10:
        return f"{v:.0f}"
    if abs(v) >= 1:
        return f"{v:.1f}"
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _heat(t: float) -> str:
    # a blue-yellow sequential ramp, monotone in luminance
    r = int(255 * (0.25 + 0.72 * t))
    g = int(255 * (0.36 + 0.55 * t))
    b = int(255 * (0.72 - 0.45 * t))
    return f"#{r:02X}{g:02X}{b:02X}"


# ----------------------------------------------------------------------- scene

def compartments_svg(scene: Scene) -> str:
    """Anatomical bands, drawn under everything else in their own named layer."""
    parts: List[str] = [f'<g id="layer-compartments" data-kind="compartments">']
    for b in scene.compartments:
        y, h = b["y"], b["h"]
        cid, style = b["id"], b.get("style", "band")
        label = b.get("label", "")
        if style == "band":
            fill = b.get("color") or "#F6F8FA"
            parts.append(f'<rect x="0" y="{_num(y)}" width="{_num(scene.w)}" '
                         f'height="{_num(h)}" fill="{_esc(fill)}" stroke="none"/>')
        elif style == "membrane":
            mid = y + h / 2.0
            for dy in (-1.0, 1.0):
                parts.append(f'<line x1="0" y1="{_num(mid + dy)}" '
                             f'x2="{_num(scene.w)}" y2="{_num(mid + dy)}" '
                             f'stroke="#AEB9C4" stroke-width="1.0"/>')
            parts.append(f'<rect x="0" y="{_num(mid - 1.0)}" width="{_num(scene.w)}" '
                         f'height="2.0" fill="#FBF6E9" stroke="none"/>')
        if style != "none":
            parts.append(f'<line x1="0" y1="{_num(y)}" x2="{_num(scene.w)}" '
                         f'y2="{_num(y)}" stroke="#DCE2E8" stroke-width="0.25" '
                         f'stroke-dasharray="1.5,1.5"/>')
        # A rotated label needs roughly 2 mm of width and as much height as the word
        # is long.  On a thin band (a membrane is 8 mm) it cannot fit and would run
        # into the neighbour, so the band is labelled only when there is room; the
        # omission is reported in result.json rather than drawn badly.
        if label and h >= 15.0:
            parts.append(f'<text x="{_num(1.5)}" y="{_num(y + h / 2.0)}" '
                         f'font-family="{_esc(scene.font_family)}" '
                         f'font-size="{_num(6.2 * MM_PER_PT)}" '
                         f'fill="#8C9AA8" text-anchor="start" '
                         f'transform="rotate(-90 {_num(1.5)} {_num(y + h / 2.0)})" '
                         f'dominant-baseline="middle">{_esc(label)}</text>')
    parts.append('</g>')
    return "".join(parts)


def render_svg(scene: Scene, path: str) -> str:
    layers: Dict[str, List[str]] = {}
    order: List[str] = []

    def push(layer: str, svg: str) -> None:
        if layer not in layers:
            layers[layer] = []
            order.append(layer)
        layers[layer].append(svg)

    for p in scene.panels:
        push(p.get("layer", "layer-panels"),
             f'<g id="{_esc(p.get("id", "panel"))}" data-kind="panel">'
             f'<rect x="{_num(p["x"])}" y="{_num(p["y"])}" width="{_num(p["w"])}" '
             f'height="{_num(p["h"])}" fill="none" stroke="#C9C9C9" stroke-width="0.25" '
             f'stroke-dasharray="2,2"/></g>')
    if scene.compartments:
        push("layer-compartments", compartments_svg(scene))
    for ch in scene.charts:
        push(ch.layer, chart_svg(ch, scene))
    # relations first, entities on top: a line that must pass a box slides behind it
    # instead of striking through the label
    pair_count: Dict[Tuple[str, str], int] = {}
    for i, e in enumerate(scene.edges):
        key = tuple(sorted((e.frm, e.to)))
        k = pair_count.get(key, 0)
        pair_count[key] = k + 1
        off = 0.0 if k == 0 else (0.9 * k if k % 2 == 1 else -0.9 * k)
        push(e.layer, edge_svg(e, scene, i, off))
    for n in scene.nodes:
        push(n.layer, node_svg(n, scene))
    for tb in scene.texts:
        push(tb.layer, text_svg(tb, scene))
    for lg in scene.legends:
        push(lg.layer, legend_svg(lg, scene))

    head = (f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" version="1.1" '
            f'width="{_num(scene.w)}{scene.unit}" height="{_num(scene.h)}{scene.unit}" '
            f'viewBox="0 0 {_num(scene.w)} {_num(scene.h)}">\n'
            f'<title>{_esc(scene.title or scene.figure_id)}</title>\n'
            f'<desc>Generated by p2core from the case materials. Layers: '
            f'{_esc(", ".join(order))}. Every element carries data-prov pointing at '
            f'result.json evidence ids.</desc>\n'
            f'{_marker_defs()}\n'
            f'<rect x="0" y="0" width="{_num(scene.w)}" height="{_num(scene.h)}" '
            f'fill="{scene.background}"/>\n')
    body = []
    for layer in order:
        body.append(f'<g id="{_esc(layer)}" data-layer="1">' + "".join(layers[layer]) + "</g>")
    svg = head + "\n".join(body) + "\n</svg>\n"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(svg)
    return svg

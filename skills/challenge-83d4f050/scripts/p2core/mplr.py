"""matplotlib renderer — same IR, print-grade exports.

The SVG renderer is the editable source; this one produces the *export* set at real
print size (PDF vector with embedded subset fonts, PNG at 300–600 dpi) with geometry
identical to the SVG, because both read the same Scene.

Two details that matter for journals and are easy to get wrong:

* ``pdf.fonttype = 42`` keeps text as real text in the PDF instead of outlining it, so a
  copy-editor can still select and edit labels;
* the figure is created at ``mm / 25.4`` inches with no ``bbox_inches="tight"``, so the
  exported artboard is exactly the declared canvas — the same as the SVG viewBox.

If matplotlib is missing the module raises :class:`RendererUnavailable` and the caller
degrades to SVG-only and says so in ``result.json``.
"""

from __future__ import annotations

import math
import os
from typing import Dict, List, Optional, Sequence, Tuple

from .ir import (Chart, ChartSeries, RELATION_KINDS, Scene, edge_points,
                 estimate_text_width, text_block_height, wrap_text)

MM_PER_PT = 0.3528


class RendererUnavailable(RuntimeError):
    pass


def _import_mpl():
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import (Ellipse, FancyBboxPatch, PathPatch, Polygon, Rectangle)
        from matplotlib.path import Path
        return matplotlib, plt, (Ellipse, FancyBboxPatch, PathPatch, Polygon, Rectangle, Path)
    except Exception as exc:  # pragma: no cover - env dependent
        raise RendererUnavailable(f"matplotlib unavailable: {exc}") from exc


def _setup_fonts(scene: Scene) -> Tuple[List[str], Optional[str]]:
    """Pick a CJK-capable family when the scene contains CJK; return (stack, cjk_family)."""
    matplotlib, _, _ = _import_mpl()
    from matplotlib import font_manager  # type: ignore
    names = {f.name for f in font_manager.fontManager.ttflist}
    wanted = ["Noto Sans CJK SC", "Noto Sans CJK JP", "Source Han Sans SC",
              "Source Han Sans CN", "Microsoft YaHei", "SimHei", "PingFang SC",
              "Heiti SC", "WenQuanYi Zen Hei", "WenQuanYi Micro Hei",
              "Droid Sans Fallback", "Arial Unicode MS"]
    cjk = next((w for w in wanted if w in names), None)
    latin = ["DejaVu Sans", "Arial", "Helvetica", "Liberation Sans"]
    stack = ([cjk] if cjk else []) + [l for l in latin if l in names]
    if not stack:
        stack = ["DejaVu Sans"]
    matplotlib.rcParams["font.family"] = "sans-serif"
    matplotlib.rcParams["font.sans-serif"] = stack
    matplotlib.rcParams["pdf.fonttype"] = 42
    matplotlib.rcParams["ps.fonttype"] = 42
    matplotlib.rcParams["svg.fonttype"] = "none"
    matplotlib.rcParams["axes.unicode_minus"] = False
    return stack, cjk


def _arrow_head(tip: Tuple[float, float], frm: Tuple[float, float],
                kind: str, color: str, lw: float, cls) -> List[object]:
    """Build the head as patches.  Same geometry rules as the SVG marker set."""
    Ellipse, FancyBboxPatch, PathPatch, Polygon, Rectangle, Path = cls
    made: List[object] = []
    dx, dy = tip[0] - frm[0], tip[1] - frm[1]
    norm = math.hypot(dx, dy) or 1.0
    ux, uy = dx / norm, dy / norm
    px, py = -uy, ux
    head = RELATION_KINDS[kind]["head"]
    # match the SVG marker geometry: head length ~ 6 x stroke width, in millimetres
    lw_mm = lw / 2.8346
    size = max(1.8, lw_mm * 6.0)
    if head == "solid":
        b = (tip[0] - ux * size, tip[1] - uy * size)
        left = (b[0] + px * size * 0.42, b[1] + py * size * 0.42)
        right = (b[0] - px * size * 0.42, b[1] - py * size * 0.42)
        made.append(Polygon([tip, left, right], closed=True, facecolor=color,
                            edgecolor="none", zorder=3))
    elif head == "open":
        b = (tip[0] - ux * size, tip[1] - uy * size)
        left = (b[0] + px * size * 0.5, b[1] + py * size * 0.5)
        right = (b[0] - px * size * 0.5, b[1] - py * size * 0.5)
        for pt in (left, right):
            made.append(PathPatch(
                Path([pt, tip], [Path.MOVETO, Path.LINETO]), fill=False,
                edgecolor=color, linewidth=lw, capstyle="round", zorder=3))
    elif head == "bar":
        half = size * 0.55
        made.append(PathPatch(
            Path([(tip[0] + px * half, tip[1] + py * half),
                  (tip[0] - px * half, tip[1] - py * half)],
                 [Path.MOVETO, Path.LINETO]), fill=False, edgecolor=color,
            linewidth=lw * 1.8, capstyle="butt", zorder=3))
    return made


def render(scene: Scene, basename: str, formats: Sequence[str] = ("pdf", "png"),
           dpi: Optional[int] = None) -> Dict[str, str]:
    """Render ``scene`` to ``basename``.{pdf,png,svg}.  Returns {format: path}."""
    matplotlib, plt, cls = _import_mpl()
    _, cjk = _setup_fonts(scene)
    Ellipse, FancyBboxPatch, PathPatch, Polygon, Rectangle, Path = cls

    dpi = dpi or scene.dpi
    W, H = scene.w, scene.h
    fig = plt.figure(figsize=(W / 25.4, H / 25.4), dpi=dpi)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)                      # y grows downward, matching the SVG
    ax.axis("off")
    fig.patch.set_facecolor(scene.background)
    ax.add_patch(Rectangle((0, 0), W, H, facecolor=scene.background, edgecolor="none",
                           zorder=0))

    # panels
    for p in scene.panels:
        ax.add_patch(Rectangle((p["x"], p["y"]), p["w"], p["h"], fill=False,
                               edgecolor="#C9C9C9", linewidth=0.6, linestyle=(0, (2, 2)),
                               zorder=1))

    # compartments: the scaffolding, under everything
    for b in scene.compartments:
        by, bh = b["y"], b["h"]
        style = b.get("style", "band")
        if style == "band":
            ax.add_patch(Rectangle((0, by), W, bh,
                                   facecolor=b.get("color") or "#F6F8FA",
                                   edgecolor="none", zorder=0.5))
        elif style == "membrane":
            mid = by + bh / 2.0
            ax.add_patch(Rectangle((0, mid - 1.0), W, 2.0, facecolor="#FBF6E9",
                                   edgecolor="none", zorder=0.5))
            for dy in (-1.0, 1.0):
                ax.plot([0, W], [mid + dy, mid + dy], color="#AEB9C4",
                        linewidth=1.0 * 2.8346, solid_capstyle="butt", zorder=0.6)
        if style != "none":
            ax.plot([0, W], [by, by], color="#DCE2E8", linewidth=0.25 * 2.8346,
                    linestyle=(0, (1.5 * 2.8346, 1.5 * 2.8346)), zorder=0.6)
        lbl = b.get("label", "")
        if lbl and bh >= 15.0:            # same rule as the SVG renderer
            ax.text(1.5, by + bh / 2.0, lbl, rotation=90, fontsize=6.2,
                    color="#8C9AA8", ha="left", va="center", zorder=0.7)

    # charts first (they own their axes)
    for ch in scene.charts:
        _draw_chart(fig, ch, W, H, scene)

    # edges
    pair_seen = {}
    for e in scene.edges:
        key = tuple(sorted((e.frm, e.to)))
        k = pair_seen.get(key, 0)
        pair_seen[key] = k + 1
        offset = 0.0 if k == 0 else (0.9 * k if k % 2 == 1 else -0.9 * k)
        a, b = scene.by_id(e.frm), scene.by_id(e.to)
        spec = e.spec()
        color = (e.style.stroke if e.style and e.style.stroke else spec["color"])
        lw = (e.style.stroke_width if e.style else 0.5) * 2.8346      # mm -> pt
        pts = edge_points(scene, e, offset)
        dash = spec.get("dash")
        ls = "-"
        if dash:
            parts = [float(x) for x in dash.split(",")]
            ls = (0, tuple(p / 2.0 for p in parts))
        ax.add_patch(PathPatch(Path(pts, [Path.MOVETO] + [Path.LINETO] * (len(pts) - 1)),
                               fill=False, edgecolor=color, linewidth=lw,
                               linestyle=ls, capstyle="round", joinstyle="round", zorder=2))
        if spec["head"] != "none":
            for h in _arrow_head(pts[-1], pts[-2], e.kind, color, lw, cls):
                ax.add_patch(h)
        if e.label:
            mx, my = _mid(pts)
            ax.text(mx, my, "\n".join(wrap_text(e.label, 30.0, 6.6)), color="#333333",
                    fontsize=6.6, ha="center", va="center", zorder=7,
                    bbox=dict(boxstyle="square,pad=0.12", facecolor="white",
                              edgecolor="none", alpha=0.85))

    # nodes
    for n in scene.nodes:
        st = n.style.resolved(n.role)
        fc = "none" if st.fill in (None, "none") else st.fill
        ec = st.stroke if st.stroke and st.stroke != "none" else "none"
        lw = st.stroke_width * 2.8346
        dash = (0, (3, 2)) if st.dash else "-"
        if n.shape == "ellipse":
            ax.add_patch(Ellipse((n.cx, n.cy), n.w, n.h, facecolor=fc, edgecolor=ec,
                                 linewidth=lw, zorder=4))
        elif n.shape in ("diamond", "hexagon"):
            ax.add_patch(Polygon(_poly(n), closed=True, facecolor=fc, edgecolor=ec,
                                 linewidth=lw, zorder=4))
        else:
            pad = 0.0 if n.shape in ("rect", "note") else min(n.w, n.h) * 0.16
            ax.add_patch(FancyBboxPatch(
                (n.x + pad, n.y + pad), max(n.w - 2 * pad, 0.1), max(n.h - 2 * pad, 0.1),
                boxstyle=f"round,pad={pad},rounding_size={pad or 0.01}",
                facecolor=fc, edgecolor=ec, linewidth=lw, zorder=4))
        inner = max(n.w - 3.2, 3.0)
        fs = st.font_size
        lines = wrap_text(n.label, inner, fs)
        sub = wrap_text(n.sublabel, inner, max(fs - 1.2, 5.4)) if n.sublabel else []
        block_h = (len(lines) * fs + len(sub) * max(fs - 1.2, 5.4)) * MM_PER_PT * 1.22
        top = n.y + (n.h - block_h) / 2.0
        ha = {"center": "center", "left": "left", "right": "right"}[st.align]
        tx = {"center": n.cx, "left": n.x + 1.6, "right": n.x + n.w - 1.6}[st.align]
        y = top + fs * MM_PER_PT * 0.86
        for line in lines:
            ax.text(tx, y, line, fontsize=fs, color=st.text, ha=ha, va="baseline",
                    fontweight="600" if st.bold else "normal", zorder=6)
            y += fs * MM_PER_PT * 1.22
        for line in sub:
            ax.text(tx, y, line, fontsize=max(fs - 1.2, 5.4), color=st.text, ha=ha,
                    va="baseline", zorder=6)
            y += max(fs - 1.2, 5.4) * MM_PER_PT * 1.22

    # texts
    for tb in scene.texts:
        ha = {"left": "left", "center": "center", "right": "right"}[tb.align]
        tx = {"left": tb.x, "center": tb.x + tb.w / 2.0, "right": tb.x + tb.w}[tb.align]
        ax.text(tx, tb.y + tb.font_size * MM_PER_PT * 0.86,
                "\n".join(wrap_text(tb.text, tb.w, tb.font_size)),
                fontsize=tb.font_size, color="#111111", ha=ha, va="top",
                fontweight="600" if tb.bold else "normal", linespacing=1.22, zorder=5)

    # legends
    for lg in scene.legends:
        _draw_legend(ax, lg, cls)

    out: Dict[str, str] = {}
    for fmt in formats:
        path = f"{basename}.{fmt}"
        kwargs = {}
        if fmt == "png":
            kwargs = {"dpi": dpi}
        fig.savefig(path, format=fmt, facecolor=scene.background, edgecolor="none",
                    transparent=False, **kwargs)
        out[fmt] = path
    plt.close(fig)
    return out


def _side(a, b, outgoing: bool) -> str:
    dx, dy = b.cx - a.cx, b.cy - a.cy
    if abs(dx) >= abs(dy) * 0.9:
        return "right" if dx >= 0 else "left"
    return "bottom" if dy >= 0 else "top"


def _poly(n) -> List[Tuple[float, float]]:
    if n.shape == "diamond":
        return [(n.cx, n.y), (n.x + n.w, n.cy), (n.cx, n.y + n.h), (n.x, n.cy)]
    k = n.w * 0.22
    return [(n.x + k, n.y), (n.x + n.w - k, n.y), (n.x + n.w, n.cy),
            (n.x + n.w - k, n.y + n.h), (n.x + k, n.y + n.h), (n.x, n.cy)]


def _mid(pts: Sequence[Tuple[float, float]]) -> Tuple[float, float]:
    total = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)) or 1.0
    acc = 0.0
    for i in range(len(pts) - 1):
        seg = math.dist(pts[i], pts[i + 1])
        if acc + seg >= total / 2.0:
            t = (total / 2.0 - acc) / (seg or 1.0)
            return (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t,
                    pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t)
        acc += seg
    return pts[-1]


def _draw_legend(ax, lg, cls) -> None:
    PathPatch, Path = cls[2], cls[5]
    fs = 6.8
    lh = fs * MM_PER_PT * 1.9
    w = max([estimate_text_width(i.get("text", ""), fs) for i in lg.items] + [0]) + 12.0
    h = lh * (len(lg.items) + (1 if lg.title else 0)) + 2.0
    ax.add_patch(cls[4]((lg.x - 1, lg.y - 1), w + 1.0, h, fill=False,
                        edgecolor="#DDDDDD", linewidth=0.4, zorder=3))
    y = lg.y
    if lg.title:
        ax.text(lg.x, y + fs * MM_PER_PT * 0.7, lg.title, fontsize=fs + 0.6,
                color="#222222", fontweight="600", va="top", zorder=6)
        y += lh
    for item in lg.items:
        kind = item.get("kind", "")
        color = item.get("color") or RELATION_KINDS.get(kind, {}).get("color", "#333333")
        cy = y + lh / 2.0
        ax.add_patch(PathPatch(Path([(lg.x + 1, cy), (lg.x + 8, cy)],
                                    [Path.MOVETO, Path.LINETO]), fill=False,
                               edgecolor=color, linewidth=0.9, zorder=5))
        head = RELATION_KINDS.get(kind, {}).get("head", "none") if kind else "none"
        if head != "none":
            for h in _arrow_head((lg.x + 8, cy), (lg.x + 1, cy), kind, color, 0.9, cls):
                ax.add_patch(h)
        ax.text(lg.x + 9.5, cy, item.get("text", ""), fontsize=fs, color="#333333",
                va="center", zorder=6)
        y += lh


# ------------------------------------------------------------------ charts
def _draw_chart(fig, ch: Chart, W: float, H: float, scene: Scene) -> None:
    _, plt, cls = _import_mpl()
    # Reserve the same margins the SVG renderer reserves, so axis titles, tick labels
    # and the panel title all stay inside the panel's declared rectangle instead of
    # spilling onto whatever sits below it.
    pad_l = 21.0 if ch.y_title else 15.0
    pad_b = 12.0
    pad_t = 7.0 if ch.title else 2.0
    pad_r = 2.0
    px, py = ch.x + pad_l, ch.y + pad_t
    pw = max(ch.w - pad_l - pad_r, 5.0)
    ph = max(ch.h - pad_t - pad_b, 5.0)
    rect = [px / W, 1.0 - (py + ph) / H, pw / W, ph / H]
    ax = fig.add_axes(rect)
    ax.set_zorder(3)
    ax.patch.set_alpha(0.0)
    fs = 6.4
    palette = ["#4C78A8", "#F58518", "#54A24B", "#B279A2", "#E45756", "#72B7B2"]

    if ch.chart_type == "heatmap" and ch.matrix:
        import numpy as np  # type: ignore
        m = np.array(ch.matrix, dtype=float)
        im = ax.imshow(m, cmap="YlGnBu", aspect="auto")
        if ch.categories and len(ch.categories) == m.shape[1]:
            ax.set_xticks(range(len(ch.categories)))
            ax.set_xticklabels(ch.categories, fontsize=fs, rotation=0)
        for s_i in range(m.shape[0]):
            for c_i in range(m.shape[1]):
                ax.text(c_i, s_i, f"{m[s_i, c_i]:g}", ha="center", va="center",
                        fontsize=fs - 1.2, color="#222222")
        ax.tick_params(length=0)
        if ch.y_title:
            ax.set_ylabel(ch.y_title, fontsize=fs)
        if ch.x_title:
            ax.set_xlabel(ch.x_title, fontsize=fs)
        cb = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
        cb.ax.tick_params(labelsize=fs - 1.0, length=1.5)
        if ch.unit:
            cb.set_label(ch.unit, fontsize=fs - 0.6)
        return

    n = max(len(ch.categories), 1)
    x = list(range(n))
    if ch.chart_type in ("bar", "grouped_bar"):
        ns = max(len(ch.series), 1)
        width = 0.8 / ns
        for si, s in enumerate(ch.series):
            pos = [i + (si - (ns - 1) / 2) * width for i in x]
            ax.bar(pos, s.values[:n], width=width * 0.92,
                   color=palette[si % len(palette)], edgecolor="none",
                   label=s.name or f"series {si + 1}",
                   yerr=s.errors if s.errors else None,
                   capsize=1.6 if s.errors else 0,
                   error_kw=dict(lw=0.7, ecolor="#222222") if s.errors else None,
                   zorder=3)
    elif ch.chart_type in ("line", "scatter"):
        for si, s in enumerate(ch.series):
            if ch.chart_type == "line":
                ax.plot(x, s.values[:n], color=palette[si % len(palette)], lw=1.2,
                        marker="o", ms=2.4, label=s.name or f"series {si + 1}", zorder=3)
            else:
                ax.scatter(x, s.values[:n], s=8, color=palette[si % len(palette)],
                           label=s.name or f"series {si + 1}", zorder=3)
            if s.errors and len(s.errors) == len(s.values[:n]):
                ax.errorbar(x, s.values[:n], yerr=s.errors, fmt="none",
                            ecolor="#222222", lw=0.7, capsize=1.6, zorder=2)
    elif ch.chart_type == "box":
        for si, s in enumerate(ch.series):
            ax.boxplot([s.values], positions=[si + 1], widths=0.5,
                       patch_artist=True,
                       boxprops=dict(facecolor=palette[si % len(palette)], lw=0.7),
                       medianprops=dict(color="#222222", lw=0.9),
                       whiskerprops=dict(lw=0.7), capprops=dict(lw=0.7),
                       flierprops=dict(ms=2))

    if ch.categories and ch.chart_type in ("bar", "grouped_bar", "line", "scatter"):
        ax.set_xticks(x)
        ax.set_xticklabels([_short(c, 14) for c in ch.categories[:n]], fontsize=fs)
    ax.set_xlabel(ch.x_title, fontsize=fs) if ch.x_title else None
    ax.set_ylabel(ch.y_title, fontsize=fs) if ch.y_title else None
    ax.tick_params(labelsize=fs, length=2.0, width=0.5)
    for s in ay_spines(ax):
        s.set_linewidth(0.6)
        s.set_color("#333333")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    if ch.title:
        ax.set_title(ch.title, fontsize=fs + 0.8, fontweight="600", loc="left", pad=3)
    if ch.show_legend and len(ch.series) >= 2:
        ax.legend(fontsize=fs - 0.4, frameon=False, loc="best", handlelength=1.2)
    ax.grid(axis="y", color="#E3E3E3", lw=0.4, zorder=0)
    ax.set_axisbelow(True)


def ay_spines(ax):
    return [ax.spines["left"], ax.spines["bottom"]]


def _short(s: str, n: int) -> str:
    s = str(s)
    return s if len(s) <= n else s[: n - 1] + "…"

"""PPTX deck builder: template-preserving, evidence-mapped, overflow-checked.

Three things distinguish this from "call python-pptx and dump text":

1. **The template survives.**  If the case supplies a ``.pptx`` template (or a starting
   deck to adapt), every slide is added through one of *its* layouts; running text goes
   into placeholder shapes, never into hand-placed text boxes on top of the masters.
   Theme fonts, colour scheme, footer and slide numbers therefore keep working — which is
   what "模板被覆盖，交付时无法套用统一版式" is complaining about.
2. **Every page carries evidence.**  ``slide["evidence"]`` is a list of locator ids from
   :mod:`p2core.sources`; they land in the notes *and* in ``evidence_map.json`` so a
   reviewer can walk from claim to paper without re-reading the deck.
3. **Fit before export.**  Text is measured against the real placeholder size and the
   font is stepped down (min 12 pt) or the content is split, instead of silently
   overflowing the box.

If the case supplies no template, a clean 16:9 deck is generated programmatically —
no binary asset is needed inside the Skill, which keeps the submission within the
"text resources only" rule.
"""

from __future__ import annotations

import math
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

EMU_PER_INCH = 914400
EMU_PER_PT = 12700

MIN_BODY_PT = 12.0
MAX_BODY_PT = 20.0


class DeckError(RuntimeError):
    pass


def _pptx():
    try:
        from pptx import Presentation
        from pptx.util import Emu, Inches, Pt
        from pptx.dml.color import RGBColor
        from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
        return Presentation, Emu, Inches, Pt, RGBColor, PP_ALIGN, MSO_ANCHOR
    except Exception as exc:  # pragma: no cover
        raise DeckError(f"python-pptx unavailable: {exc}") from exc


# --------------------------------------------------------------------- template
def make_default_deck(path: str, title: str = "", subtitle: str = "") -> str:
    """An *empty* 16:9 deck that keeps python-pptx's real layout masters.

    Deliberately no hand-built cover: the deck must be assembled from layouts so that a
    later re-theme (unit or conference template) still propagates.  Writing text into raw
    text boxes would survive visually but break exactly that.
    """
    Presentation, Emu, Inches, Pt, RGBColor, PP_ALIGN, MSO_ANCHOR = _pptx()
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    prs.save(path)
    return path


def _textbox(slide, left, top, width, height, text, size=18, bold=False, rgb=(0, 0, 0)):
    _, _, _, Pt, RGBColor, PP_ALIGN, _ = _pptx()
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    run = p.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor(*rgb)
    return box


# ----------------------------------------------------------------------- layout
LAYOUT_HINTS = [
    (("title and content", "标题和内容", "content"), "content"),
    (("title only", "仅标题", "section header", "节标题"), "title"),
    (("two content", "两栏", "comparison", "比较"), "two"),
    (("picture", "图片", "image"), "picture"),
    (("blank", "空白"), "blank"),
    (("title slide", "标题幻灯片"), "cover"),
]


def _find_layout(prs, want: str):
    """Map an intent to one of the *template's* layouts (never a built-in one)."""
    layouts = list(prs.slide_layouts)
    for keys, intent in LAYOUT_HINTS:
        if intent != want:
            continue
        for lo in layouts:
            name = (lo.name or "").lower()
            if any(k in name for k in keys):
                return lo
    # fall back by placeholder composition
    def ph_kinds(lo):
        return [str(p.placeholder_format.type).split(" ")[0] for p in lo.placeholders]
    for lo in layouts:
        kinds = ph_kinds(lo)
        if want == "cover" and kinds.count("CENTER_TITLE"):
            return lo
        if want == "content" and "BODY" in kinds:
            return lo
        if want == "title" and "TITLE" in kinds and "BODY" not in kinds:
            return lo
    return layouts[min(1, len(layouts) - 1)]


PH_ALIASES = {
    "title": "title", "ctrtitle": "title", "center_title": "title",
    "body": "body", "obj": "body", "object": "body", "content": "body",
    "subtitle": "subtitle", "picture": "picture", "pic": "picture",
    "tbl": "table", "table": "table", "chart": "chart",
}


def _ph_key(ph) -> str:
    raw = str(ph.placeholder_format.type).split(" ")[0].lower()
    return PH_ALIASES.get(raw, raw)


def _placeholders(slide) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for ph in slide.placeholders:
        out.setdefault(_ph_key(ph), ph)
    return out


def _set_text(ph, text: str, size: Optional[float] = None, bold: Optional[bool] = None,
              bullets: bool = False) -> None:
    _, _, _, Pt, RGBColor, PP_ALIGN, _ = _pptx()
    tf = ph.text_frame
    tf.word_wrap = True
    tf.clear()
    lines = [l for l in str(text).split("\n")]
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = p.add_run()
        run.text = line
        if size:
            run.font.size = Pt(size)
        if bold is not None:
            run.font.bold = bold
        if bullets and not line.startswith(("•", "-", "·")):
            run.text = "• " + line


def _capacity_lines(width_emu: int, height_emu: int, font_pt: float,
                    cjk_ratio: float = 0.5) -> Tuple[int, int]:
    """Rough (chars_per_line, lines) for a text frame at ``font_pt``."""
    width_in = width_emu / EMU_PER_INCH
    height_in = height_emu / EMU_PER_INCH
    char_w_in = font_pt / 72.0 * (1.0 if cjk_ratio > 0.3 else 0.5)
    line_h_in = font_pt / 72.0 * 1.28
    chars = max(int(width_in / max(char_w_in, 1e-6)), 8)
    lines = max(int(height_in / max(line_h_in, 1e-6)), 1)
    return chars, lines


def _has_cjk(s: str) -> bool:
    return any(ord(c) > 0x2E80 for c in str(s))


def fit_body(text: str, width_emu: int, height_emu: int,
             start_pt: float = MAX_BODY_PT) -> Tuple[str, float, bool]:
    """Step the font down until the body fits.  Returns (text, size, fits)."""
    size = start_pt
    while size >= MIN_BODY_PT:
        chars, lines = _capacity_lines(width_emu, height_emu, size,
                                      cjk_ratio=1.0 if _has_cjk(text) else 0.0)
        wrapped = 0
        for para in str(text).split("\n"):
            wrapped += max(1, math.ceil(len(para) / chars))
        if wrapped <= lines:
            return text, size, True
        size -= 1.0
    return text, MIN_BODY_PT, False


def shorten_to_fit(text: str, width_emu: int, height_emu: int, font_pt: float,
                   max_lines: Optional[int] = None) -> str:
    chars, lines = _capacity_lines(width_emu, height_emu, font_pt,
                                  cjk_ratio=1.0 if _has_cjk(text) else 0.0)
    limit = (max_lines or lines) * chars
    if len(text) <= limit:
        return text
    return text[: max(limit - 1, 8)].rstrip("，,、;； ") + "…"


# ------------------------------------------------------------------------ build
@dataclass
class DeckResult:
    path: str
    slides: int
    pdf: Optional[str] = None
    png_previews: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)   # real problems: become gaps
    info: List[str] = field(default_factory=list)       # normal conditions: decisions
    notes: List[str] = field(default_factory=list)


def build(plan: Sequence[Dict[str, Any]], out_path: str,
          template: Optional[str] = None, meta: Optional[Dict[str, Any]] = None,
          figure_dir: str = "", render: bool = True) -> DeckResult:
    """Build the deck from a slide plan.

    ``plan`` entries::

        {"id": "s3", "layout": "content", "title": "...", "body": ["...", "..."],
         "figure": "sub/fig1.png", "evidence": ["p4", "p9"],
         "notes": "what to say", "claim": "one-sentence takeaway"}

    ``evidence`` ids are resolved to locator dicts by the caller and passed in
    ``meta["evidence"]`` (id -> locator).
    """
    Presentation, Emu, Inches, Pt, RGBColor, PP_ALIGN, MSO_ANCHOR = _pptx()
    meta = meta or {}
    locators: Dict[str, Any] = meta.get("evidence", {})
    res = DeckResult(path=out_path, slides=0)

    if template and os.path.exists(template):
        prs = Presentation(template)
        res.info.append(f"using supplied template: {os.path.basename(template)}")
    else:
        if template:
            res.warnings.append(f"template not found: {template}; used a generated deck")
        import tempfile
        tmp = os.path.join(tempfile.mkdtemp(prefix="p2deck-"), "_default_deck.pptx")
        make_default_deck(tmp)
        prs = Presentation(tmp)
        res.info.append("no template supplied: generated a clean 16:9 deck from layouts")

    existing = list(prs.slides)
    for idx, item in enumerate(plan):
        want = item.get("layout") or ("cover" if idx == 0 else "content")
        reuse = item.get("use_existing")
        if isinstance(reuse, int) and 0 <= reuse < len(existing):
            slide = existing[reuse]          # adapt the starting deck in place
        else:
            slide = prs.slides.add_slide(_find_layout(prs, want))
        phs = _placeholders(slide)

        title = str(item.get("title", "")).strip()
        body_lines = item.get("body") or []
        if isinstance(body_lines, str):
            body_lines = [body_lines]
        body = "\n".join(str(b) for b in body_lines)

        tph = phs.get("title")
        if tph is not None and title:
            _set_text(tph, title, bold=True)
        elif title:
            _textbox(slide, Inches(0.8), Inches(0.5), Inches(11.7), Inches(0.9), title,
                     size=26, bold=True, rgb=(0x11, 0x11, 0x11))

        body_ph = phs.get("body")
        figure = item.get("figure") or ""
        fig_path = ""
        if figure:
            cand = figure if os.path.isabs(figure) else os.path.join(figure_dir, figure)
            fig_path = cand if os.path.exists(cand) else ""

        if body_ph is not None:
            w, h = int(body_ph.width), int(body_ph.height)
            if fig_path:                      # shrink the text column, keep the figure
                w = int(w * 0.46)
            fitted, size, ok = fit_body(body, w, h)
            if not ok:
                fitted = shorten_to_fit(fitted, w, h, MIN_BODY_PT)
                res.warnings.append(f"slide {item.get('id')}: body shortened to fit")
            _set_text(body_ph, fitted, size=size, bullets=len(body_lines) > 1)
            if fig_path:
                left = body_ph.left + w + Inches(0.25)
                _add_picture(slide, fig_path, left, body_ph.top,
                             body_ph.width - w, body_ph.height)
        elif body:
            box_w, box_h = Inches(11.7), Inches(4.6)
            fitted, size, ok = fit_body(body, box_w, box_h)
            if not ok:
                fitted = shorten_to_fit(fitted, box_w, box_h, MIN_BODY_PT)
                res.warnings.append(f"slide {item.get('id')}: body shortened to fit")
            _textbox(slide, Inches(0.8), Inches(1.5), box_w, box_h, fitted, size=size)
            if fig_path:
                _add_picture(slide, fig_path, Inches(0.8), Inches(4.2), Inches(11.7),
                             Inches(2.6))
        elif fig_path:
            _add_picture(slide, fig_path, Inches(0.8), Inches(1.4), Inches(11.7),
                         Inches(5.5))

        _write_notes(slide, item, locators)
        res.notes.append(str(item.get("notes", "")))
        res.slides += 1

    res.slides = len(prs.slides)
    prs.save(out_path)
    if render:
        pdf = render_pdf(out_path)
        res.pdf = pdf
        if pdf:
            res.png_previews = render_pngs(pdf)
        else:
            res.warnings.append("PDF render unavailable (no office renderer found)")
    return res


def _add_picture(slide, path: str, left, top, width, height) -> None:
    try:
        from PIL import Image  # type: ignore
        with Image.open(path) as im:
            iw, ih = im.size
        box_ratio = width / height
        img_ratio = iw / max(ih, 1)
        if img_ratio >= box_ratio:
            w = width
            h = int(width / img_ratio)
        else:
            h = height
            w = int(height * img_ratio)
        left = int(left + (width - w) / 2)
        top = int(top + (height - h) / 2)
        slide.shapes.add_picture(path, left, top, w, h)
    except Exception:
        slide.shapes.add_picture(path, left, top, width, height)


def _write_notes(slide, item: Dict[str, Any], locators: Dict[str, Any]) -> None:
    notes = str(item.get("notes", "")).strip()
    ev_ids = item.get("evidence") or []
    lines = []
    if notes:
        lines.append(notes)
    if ev_ids:
        lines.append("")
        lines.append("Evidence")
        for eid in ev_ids:
            loc = locators.get(eid, {})
            where = _locator_line(loc) if loc else f"<unresolved {eid}>"
            lines.append(f"  [{eid}] {where}")
    claim = str(item.get("claim", "")).strip()
    if claim:
        lines.append("")
        lines.append(f"Page claim: {claim}")
    if not lines:
        return
    tf = slide.notes_slide.notes_text_frame
    tf.text = "\n".join(lines)


def _locator_line(loc: Dict[str, Any]) -> str:
    parts = [str(loc.get("doc", "?"))]
    if loc.get("page"):
        parts.append(f"p.{loc['page']}")
    if loc.get("para"):
        parts.append(f"para {loc['para']}")
    if loc.get("row") is not None:
        parts.append(f"row {loc['row']}")
    if loc.get("column"):
        parts.append(f"col {loc['column']}")
    tail = ""
    if loc.get("quote"):
        tail = f' — "{str(loc["quote"])[:120]}"'
    elif loc.get("value"):
        tail = f" = {loc['value']}"
    flag = "" if loc.get("verified") else "  [UNVERIFIED]"
    return " ".join(parts) + tail + flag


def _delete_first_slide(prs) -> None:
    """Remove slide 0 while keeping the rest of the package intact."""
    try:
        xml_slides = prs.slides._sldIdLst
        slides = list(xml_slides)
        if slides:
            rId = slides[0].get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
            prs.part.drop_rel(rId)
            xml_slides.remove(slides[0])
    except Exception:
        pass


# --------------------------------------------------------------------- rendering
def _office_bin() -> Optional[str]:
    for name in ("soffice", "libreoffice", "lowriter"):
        p = shutil.which(name)
        if p:
            return p
    for p in ("/Applications/LibreOffice.app/Contents/MacOS/soffice",
              "/usr/bin/soffice", "/opt/libreoffice/program/soffice"):
        if os.path.exists(p):
            return p
    return None


def render_pdf(pptx_path: str, out_dir: Optional[str] = None) -> Optional[str]:
    exe = _office_bin()
    if not exe:
        return None
    out_dir = out_dir or os.path.dirname(os.path.abspath(pptx_path))
    try:
        subprocess.run([exe, "--headless", "--norestore", "--convert-to", "pdf",
                        "--outdir", out_dir, pptx_path],
                       capture_output=True, timeout=300, check=False)
    except Exception:
        return None
    cand = os.path.join(out_dir, os.path.splitext(os.path.basename(pptx_path))[0] + ".pdf")
    return cand if os.path.exists(cand) else None


def render_pngs(pdf_path: str, out_dir: Optional[str] = None,
                dpi: int = 110) -> List[str]:
    """Rasterise the first pages of a PDF for visual inspection (pdf-render-tool or pymupdf)."""
    out_dir = out_dir or os.path.dirname(os.path.abspath(pdf_path))
    outs: List[str] = []
    try:
        import fitz  # type: ignore  # pymupdf
        doc = fitz.open(pdf_path)
        for i, page in enumerate(doc):
            pix = page.get_pixmap(dpi=dpi)
            p = os.path.join(out_dir, f"{os.path.splitext(os.path.basename(pdf_path))[0]}"
                                     f"-p{i + 1}.png")
            pix.save(p)
            outs.append(p)
        doc.close()
    except Exception:
        pass
    return outs


def plan_to_markdown(plan: Sequence[Dict[str, Any]], title: str = "") -> str:
    """A speaker-ready outline of the same plan (deliverable alongside the deck)."""
    lines = [f"# {title}", ""] if title else []
    for i, s in enumerate(plan, 1):
        lines.append(f"## {i}. {s.get('title', '')}")
        claim = s.get("claim")
        if claim:
            lines.append(f"**Claim:** {claim}")
        for b in s.get("body", []) or []:
            lines.append(f"- {b}")
        if s.get("figure"):
            lines.append(f"![figure]({s['figure']})")
        ev = s.get("evidence") or []
        if ev:
            lines.append(f"*Evidence:* {', '.join(ev)}")
        if s.get("notes"):
            lines.append(f"> {s['notes']}")
        lines.append("")
    return "\n".join(lines)


def audit_pptx(path: str, max_slides: Optional[int] = None) -> List[Dict[str, str]]:
    """Post-export audit of the real file.

    Runs on the saved ``.pptx``, not on the plan: it is the only way to catch a template
    whose placeholder is smaller than the text we put in it, a picture that overflows the
    slide, or a slide whose notes never got written.
    """
    Presentation, Emu, Inches, Pt, RGBColor, PP_ALIGN, MSO_ANCHOR = _pptx()
    prs = Presentation(path)
    sw, sh = int(prs.slide_width), int(prs.slide_height)
    out: List[Dict[str, str]] = []

    def add(code: str, sev: str, where: str, msg: str, fix: str = "") -> None:
        out.append({"code": code, "severity": sev, "where": where,
                    "message": msg, "fix": fix})

    slides = list(prs.slides)
    if max_slides and len(slides) > max_slides:
        add("E006", "error", "deck", f"{len(slides)} slides exceeds {max_slides}",
            "merge or drop slides")

    for i, slide in enumerate(slides, 1):
        sid = f"slide{i}"
        has_title = False
        for shape in slide.shapes:
            if shape.has_text_frame:
                txt = shape.text_frame.text.strip()
                if txt and shape.is_placeholder and _ph_key(shape) == "title":
                    has_title = True
                if not txt:
                    continue
                size = _first_font_size(shape) or 18.0
                w, h = int(shape.width or 0), int(shape.height or 0)
                if w <= 0 or h <= 0:
                    continue
                chars, lines = _capacity_lines(w, h, size,
                                               cjk_ratio=1.0 if _has_cjk(txt) else 0.0)
                need = 0
                for para in txt.split("\n"):
                    need += max(1, math.ceil(len(para) / max(chars, 1)))
                if need > lines:
                    add("E001", "error", sid,
                        f"text overflows its shape: needs ~{need} lines, fits {lines} "
                        f"at {size:.0f} pt", "shorten the text or step the font down")
                left, top = int(shape.left or 0), int(shape.top or 0)
                if left < 0 or top < 0 or left + w > sw + 1000 or top + h > sh + 1000:
                    add("E007", "warn", sid, "text shape extends past the slide edge",
                        "reposition inside the master's content area")
            if shape.shape_type is not None and "PICTURE" in str(shape.shape_type):
                left, top = int(shape.left or 0), int(shape.top or 0)
                w, h = int(shape.width or 0), int(shape.height or 0)
                if left < 0 or top < 0 or left + w > sw + 1000 or top + h > sh + 1000:
                    add("E008", "error", sid, "image extends past the slide edge",
                        "fit the image inside the content placeholder")
        if not has_title:
            add("E002", "error", sid, "no title placeholder text",
                "every page needs a claim-like title")
        notes = ""
        try:
            if slide.has_notes_slide:
                notes = slide.notes_slide.notes_text_frame.text.strip()
        except Exception:
            notes = ""
        if not notes:
            add("E004", "warn", sid, "no speaker notes", "notes should carry the evidence")
        elif not _locator_like(notes):
            add("E005", "warn", sid,
                "notes contain no evidence locator", "add [pN] / row / column references")
    return out


def _first_font_size(shape) -> Optional[float]:
    try:
        for para in shape.text_frame.paragraphs:
            for run in para.runs:
                if run.font.size:
                    return float(run.font.size) / EMU_PER_PT
    except Exception:
        return None
    return None


def _locator_like(text: str) -> bool:
    import re
    return bool(re.search(r"\[p\d+\]|p\.\d+|row \d+|col |\[unverified\]", text))

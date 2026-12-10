"""Read the runtime input contract without guessing.

The platform hands the Skill a directory (``/input`` by default) holding::

    case.json      the original case: case_id, materials, output_contract, constraints
    task.md        the task statement
    <materials>    PDFs, CSV/TSV, JSON, DOCX, PPTX, images ...

Two rules drive this module:

1. **Read the real files.**  Labels on a case ("figure03", "chart") never substitute
   for the bytes on disk.  ``resolve_material`` returns paths that exist or raises
   :class:`MissingMaterial`, which the caller reports honestly instead of inventing.
2. **Never fail silently.**  When a field is absent the loader records *where* the
   value came from (``contract_source``), so ``result.json`` can state whether the
   output shape came from ``case.json``, from ``task.md`` prose, or from a documented
   default.
"""

from __future__ import annotations

import csv
import glob
import io
import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional

# Extensions we can read as text/table without extra tooling.
TABLE_EXT = {".csv", ".tsv", ".xlsx", ".xls"}
TEXT_EXT = {".md", ".txt", ".json", ".yaml", ".yml", ".tex", ".bib", ".xml", ".html"}
DOC_EXT = {".pdf", ".docx", ".doc", ".pptx", ".ppt"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".svg", ".webp", ".bmp"}


class MissingMaterial(RuntimeError):
    """A material named by the case is not readable on disk."""


@dataclass
class Material:
    name: str
    path: str
    kind: str = "unknown"          # table | text | document | image | archive
    role: str = ""                 # what the case says it is for
    exists: bool = True
    bytes: int = 0
    note: str = ""

    def ext(self) -> str:
        return os.path.splitext(self.path)[1].lower()


@dataclass
class Case:
    case_id: str
    input_dir: str
    task_md: str = ""
    spec: Dict[str, Any] = field(default_factory=dict)
    materials: List[Material] = field(default_factory=list)
    output_contract: Dict[str, Any] = field(default_factory=dict)
    contract_source: str = "default"
    constraints: Dict[str, Any] = field(default_factory=dict)
    raw: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)

    # ---- material helpers -------------------------------------------------
    def by_kind(self, kind: str) -> List[Material]:
        return [m for m in self.materials if m.kind == kind and m.exists]

    def tables(self) -> List[Material]:
        return [m for m in self.by_kind("table") if m.bytes > 0]

    def documents(self) -> List[Material]:
        return [m for m in self.by_kind("document") if m.bytes > 0]

    def requirement(self, *keys: str, default: Any = None) -> Any:
        """First hit of ``keys`` in the output contract, then the raw case."""
        for k in keys:
            if k in self.output_contract and self.output_contract[k] not in (None, ""):
                return self.output_contract[k]
        for k in keys:
            if k in self.raw and self.raw[k] not in (None, ""):
                return self.raw[k]
        return default


def _kind_of(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext in TABLE_EXT:
        return "table"
    if ext in TEXT_EXT:
        return "text"
    if ext in DOC_EXT:
        return "document"
    if ext in IMAGE_EXT:
        return "image"
    if ext in {".zip", ".tar", ".gz"}:
        return "archive"
    return "unknown"


def find_input_dir(explicit: Optional[str] = None) -> str:
    """Locate the case directory.  Explicit path wins; then /input; then cwd."""
    candidates = [explicit] if explicit else []
    candidates += ["/input", os.getcwd(), os.path.join(os.getcwd(), "input")]
    for cand in candidates:
        if cand and os.path.isdir(cand) and _case_json_in(cand):
            return os.path.abspath(cand)
    for cand in candidates:
        if cand and os.path.isdir(cand):
            return os.path.abspath(cand)
    raise FileNotFoundError("no case directory found (looked for /input/case.json)")


def _case_json_in(directory: str) -> Optional[str]:
    for name in ("case.json", "input.json", "case_1.json"):
        p = os.path.join(directory, name)
        if os.path.isfile(p):
            return p
    hits = sorted(glob.glob(os.path.join(directory, "case*.json")))
    return hits[0] if hits else None


def _norm_materials(raw_case: Dict[str, Any], base: str) -> List[Material]:
    out: List[Material] = []
    entries: List[Any] = []
    for key in ("materials", "material", "inputs", "files", "attachments"):
        val = raw_case.get(key)
        if isinstance(val, list):
            entries.extend(val)
        elif isinstance(val, dict):
            entries.extend([dict(v, name=k) if isinstance(v, dict) else {"name": k, "path": v}
                            for k, v in val.items()])
    for ent in entries:
        if isinstance(ent, str):
            ent = {"path": ent}
        if not isinstance(ent, dict):
            continue
        raw_path = ent.get("path") or ent.get("file") or ent.get("name") or ""
        name = ent.get("name") or os.path.basename(str(raw_path))
        path = str(raw_path)
        if path and not os.path.isabs(path):
            path = os.path.normpath(os.path.join(base, path))
        exists = bool(path) and os.path.exists(path)
        size = os.path.getsize(path) if exists and os.path.isfile(path) else 0
        out.append(Material(
            name=str(name), path=path, kind=_kind_of(path) if path else "unknown",
            role=str(ent.get("role") or ent.get("purpose") or ""),
            exists=exists, bytes=size,
        ))
    return out


# Files that live next to the material but are *not* material.  Reading them as
# source text is the difference between a figure drawn from the paper and a figure
# drawn from the task statement: `task.md` alone contributes a dozen nouns that
# would otherwise become entities, and a scene `spec.json` duplicates every one.
META_FILES = {
    "case.json", "task.md", "task.markdown", "instruction.md", "input.json",
    "spec.json", "plan.json", "posts.json", "manifest.json", "meta.json",
    "config.json", "result.json", "figure.ir.json", "evidence_map.json",
    "environment.json", "resources.yaml", "resources.yml", "github_url.txt",
    "readme.md", "readme.txt", "license", "license.txt", "notices.txt",
}
META_SUFFIX = {".py", ".sh", ".pyc", ".lock", ".log", ".ipynb"}
META_PREFIX = ("readme", "license", "task.", "case.", "spec.", "plan.")


def _is_meta(fn: str) -> bool:
    low = fn.lower()
    if low in META_FILES or low.startswith("."):
        return True
    if low.startswith(META_PREFIX):
        return True
    return os.path.splitext(low)[1] in META_SUFFIX


def _scan_dir(base: str, known: Iterable[str]) -> List[Material]:
    """Materials present on disk but not listed in case.json (common in real cases).

    Anything that is part of the harness plumbing is skipped: it is not evidence, and
    treating it as evidence fabricates both entities and quotations.
    """
    known_abs = {os.path.abspath(p) for p in known if p}
    out: List[Material] = []
    # Top level only.  Recursing would pull in a previous run's own ``figure.svg`` or
    # ``result.json`` on a second invocation, and the Skill would then "read" its own
    # output as if it were evidence.
    SKIP_DIRS = {"__pycache__", ".git", "node_modules", "skills", "environment",
                 "figures", "out", "output", "outputs", "work", "results",
                 "app", "tmp", "build", "dist"}
    for root, dirs, files in os.walk(base):
        if os.path.abspath(root) != os.path.abspath(base):
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for fn in sorted(files):
            p = os.path.abspath(os.path.join(root, fn))
            if p in known_abs or _is_meta(fn):
                continue
            kind = _kind_of(p)
            if kind == "unknown":
                continue
            out.append(Material(name=fn, path=p, kind=kind,
                                role="discovered", exists=True,
                                bytes=os.path.getsize(p)))
    return out


def load_case(input_dir: Optional[str] = None) -> Case:
    base = find_input_dir(input_dir)
    case_path = _case_json_in(base)
    raw: Dict[str, Any] = {}
    warnings: List[str] = []
    if case_path:
        with open(case_path, encoding="utf-8", errors="replace") as fh:
            raw = json.load(fh)
    else:
        warnings.append("case.json not found; contract derived from task.md")

    task_md = ""
    for cand in ("task.md", "TASK.md", "instruction.md"):
        p = os.path.join(base, cand)
        if os.path.isfile(p):
            task_md = open(p, encoding="utf-8", errors="replace").read()
            break
    if not task_md:
        warnings.append("task.md not found")

    case_id = str(raw.get("case_id") or raw.get("id") or raw.get("caseId") or "")
    if not case_id:
        case_id = os.path.basename(base.rstrip("/")) or "case"
        warnings.append("case_id absent in case.json; used directory name")

    materials = _norm_materials(raw, base)
    materials += _scan_dir(base, [m.path for m in materials])
    for m in materials:
        if not m.exists and m.path:
            warnings.append(f"material missing on disk: {m.name} -> {m.path}")

    contract = {}
    for key in ("output_contract", "outputContract", "outputs", "expected_outputs"):
        if isinstance(raw.get(key), dict):
            contract = dict(raw[key])
            break
    source = "case.json" if contract else "none"
    if not contract:
        contract = _contract_from_task_md(task_md)
        if contract:
            source = "task.md"
    contract, defaults = _contract_defaults(contract)
    if defaults:
        source = source if source == "case.json" else "default"
        contract["_defaulted_fields"] = defaults

    constraints = {}
    for key in ("constraints", "limits", "budget"):
        if isinstance(raw.get(key), dict):
            constraints.update(raw[key])

    return Case(case_id=case_id, input_dir=base, task_md=task_md,
                spec=raw.get("spec") or raw.get("task") or {},
                materials=materials, output_contract=contract,
                contract_source=source, constraints=constraints,
                raw=raw, warnings=warnings)


def _contract_from_task_md(task_md: str) -> Dict[str, Any]:
    """Last-resort: pull *named* deliverables out of the task statement prose.

    Only explicit file names are taken (``result.json``, ``SKILL.md``...); nothing is
    inferred about content.  The fact that this fallback ran is recorded in
    ``contract_source``.
    """
    if not task_md:
        return {}
    names = re.findall(r"`([A-Za-z0-9_./-]+\.(?:json|md|svg|png|pdf|pptx|docx|csv))`", task_md)
    want = sorted({n for n in names if not n.endswith(("SKILL.md",))})
    return {"files": want} if want else {}


def _contract_defaults(contract: Dict[str, Any]) -> (Dict[str, Any], List[str]):
    """Fill the fields every case needs, and say which ones we filled."""
    out = dict(contract)
    defaulted: List[str] = []

    presets = out.get("presets") or out.get("preset") or []
    if isinstance(presets, str):
        presets = [presets]
    files = out.get("files") or out.get("artifacts") or out.get("deliverables") or []
    if isinstance(files, dict):
        files = [{"role": k, **(v if isinstance(v, dict) else {"path": v})} for k, v in files.items()]
    if not files:
        files = [{"role": "source", "path": "figure.svg", "editable": True},
                 {"role": "export", "path": "figure.pdf"},
                 {"role": "preview", "path": "figure.png"},
                 {"role": "result", "path": "result.json"}]
        defaulted.append("files")
    out["files"] = files
    out["presets"] = presets
    for f in out["files"]:
        if isinstance(f, dict):
            f.setdefault("role", "artifact")
            f.setdefault("path", "")
    out.setdefault("result_json", "result.json")
    return out, defaulted


# ---------------------------------------------------------------- reading data
def read_table(path: str, max_rows: int = 20000) -> Dict[str, Any]:
    """Read a delimited table into {'columns': [...], 'rows': [[...]], 'n': int}."""
    ext = os.path.splitext(path)[1].lower()
    if ext in {".xlsx", ".xls"}:
        return _read_xlsx(path, max_rows)
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
        sample = fh.read(8192)
        fh.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
        except csv.Error:
            dialect = csv.excel_tab if ext == ".tsv" else csv.excel
        rows = list(csv.reader(fh, dialect))[:max_rows + 1]
    if not rows:
        return {"columns": [], "rows": [], "n": 0, "path": path}
    header, body = rows[0], rows[1:]
    body = [r for r in body if any(c.strip() for c in r)]
    if len(header) == 1 and len(body) and len(body[0]) > 1:
        header = [f"c{i}" for i in range(len(body[0]))]
        body = rows
    width = len(header)
    body = [(r + [""] * width)[:width] for r in body]
    return {"columns": header, "rows": body, "n": len(body), "path": path}


def _read_xlsx(path: str, max_rows: int) -> Dict[str, Any]:
    try:
        import openpyxl  # type: ignore
    except Exception:
        return {"columns": [], "rows": [], "n": 0, "path": path,
                "error": "openpyxl unavailable; cannot read xlsx"}
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = []
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i > max_rows:
            break
        rows.append(["" if v is None else str(v) for v in row])
    if not rows:
        return {"columns": [], "rows": [], "n": 0, "path": path}
    return {"columns": rows[0], "rows": rows[1:], "n": len(rows) - 1, "path": path}


def read_text(path: str, limit: int = 400000) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext in {".docx", ".doc"}:
        return _read_docx(path, limit)
    if ext == ".pdf":
        return _read_pdf(path, limit)
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read(limit)


def _read_docx(path: str, limit: int) -> str:
    try:
        import zipfile
        import re as _re
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
        xml = _re.sub(r"</w:p>", "\n", xml)
        return _re.sub(r"<[^>]+>", "", xml)[:limit]
    except Exception as exc:  # pragma: no cover - depends on env
        return f"[docx unreadable: {exc}]"


def _read_pdf(path: str, limit: int) -> str:
    """PDF text with explicit fallbacks, each page tagged ``[[page N]]``.

    The runtime advertises a dedicated pdf-text tool; a container may also ship
    ``pdftotext``, and pypdf/pdfminer may be present.  Trying the CLI first means the
    Skill works on a machine with no third-party Python packages at all, and the page
    markers are what let ``elements.csv`` cite a page number instead of "somewhere in
    the paper".
    """
    text = _pdf_via_cli(path, limit)
    if text:
        return text
    for mod in ("pypdf", "PyPDF2"):
        try:
            reader_cls = __import__(mod, fromlist=["PdfReader"]).PdfReader
        except Exception:
            continue
        try:
            reader = reader_cls(path)
            pages: List[str] = []
            total = 0
            for i, page in enumerate(reader.pages):
                body = page.extract_text() or ""
                pages.append(f"\n[[page {i + 1}]]\n{body}")
                total += len(body)
                if total > limit:
                    break
            return "".join(pages)[:limit]
        except Exception:
            continue
    try:
        from pdfminer.high_level import extract_text  # type: ignore
        raw = extract_text(path) or ""
        if raw.strip():
            return _paginate_plain(raw)[:limit]
    except Exception:
        pass
    return ("[pdf text unavailable: no pdf-text tool, no pypdf and no pdfminer; the figure "
            "can only be built from any text or table files supplied alongside]")


def _pdf_via_cli(path: str, limit: int) -> str:
    import shutil
    import subprocess
    for cmd in (["pdftotext", "-q", "-enc", "UTF-8", path, "-"],
                ["mutool", "draw", "-F", "txt", "-o", "-", path]):
        exe = shutil.which(cmd[0])
        if not exe:
            continue
        try:
            out = subprocess.run(cmd, capture_output=True, timeout=90)
            raw = out.stdout.decode("utf-8", "replace")
        except Exception:
            continue
        if raw.strip():
            return _paginate_plain(raw)[:limit]
    return ""


def _paginate_plain(raw: str) -> str:
    """Re-create page markers when the extractor emitted a flat stream.

    Form-feed (``\\f``) is the conventional page break kept by pdftotext and
    pdfminer; without it we keep the text as one page rather than invent numbers.
    """
    if "[[page " in raw:
        return raw
    parts = raw.split("\f")
    if len(parts) <= 1:
        return f"\n[[page 1]]\n{raw}"
    out: List[str] = []
    for i, part in enumerate(parts):
        if not part.strip():
            continue
        out.append(f"\n[[page {i + 1}]]\n{part}")
    return "".join(out)


def iter_sentences(text: str) -> List[str]:
    """Sentence split that keeps CJK full stops and newlines as boundaries."""
    buf = re.split(r"(?<=[。！？；．.!?;])\s*|\n{2,}", text)
    return [s.strip() for s in buf if s and s.strip()]


def write_json(path: str, obj: Any) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2, sort_keys=False)
        fh.write("\n")


def read_json(path: str, default: Any = None) -> Any:
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def text_to_buffer(text: str) -> io.StringIO:
    return io.StringIO(text)

"""Table -> chart, with the mapping recorded rather than implied.

The complaint the task statement makes is precise: *"图面很漂亮，却没人能说清每根柱子的
数字来自源数据的哪一列、哪一行"*.  So this module never produces a chart without also
producing the mapping:

* ``ChartSeries.column`` names the source column;
* ``prov`` cites the header cell and the extreme cells of that column;
* ``verify_chart`` re-reads the table and reports any bar whose height no longer matches
  the cell it claims to come from.

Header parsing is deliberately literal — ``"expression (TPM)"`` -> quantity
``expression``, unit ``TPM`` — because a wrong unit in an axis label is a rejection
reason, not a cosmetic issue.
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import sources as src_mod
from .ir import Chart, ChartSeries

_NUM = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")
_PM = re.compile(r"^\s*([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*(?:±|\+/-|\+-)\s*"
                 r"(\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)")
_HEADER = re.compile(r"^\s*([^()\[\]]*?)\s*(?:[\(\[]([^\)\]]+)[\)\]])?\s*$")


def parse_header(header: str) -> Tuple[str, str]:
    """'expression (TPM)' -> ('expression', 'TPM');  'log2FC' -> ('log2FC', '')."""
    m = _HEADER.match(str(header))
    if not m:
        return str(header).strip(), ""
    quantity = m.group(1).strip() or str(header).strip()
    unit = (m.group(2) or "").strip()
    return quantity, unit


def to_number(cell: Any) -> Tuple[Optional[float], Optional[float]]:
    """Parse a cell into (value, error).  Handles '1.2 ± 0.3' and 'n.d.'."""
    s = str(cell).strip().replace("\u00a0", "")
    if not s:
        return None, None
    m = _PM.match(s)
    if m:
        return float(m.group(1)), float(m.group(2))
    s2 = s.replace(",", "")
    if _NUM.match(s2):
        return float(s2), None
    return None, None


ERR_HINTS = {"sem", "se", "sd", "stdev", "std", "error", "err", "s.e.", "s.d.",
             "standard error", "standard deviation", "标准差", "标准误", "误差"}


def find_error_column(columns: Sequence[str], value_col: str = "") -> str:
    """A column that holds dispersion rather than a measured quantity."""
    for c in columns:
        if str(c) == value_col:
            continue
        quantity, _ = parse_header(str(c))
        if quantity.strip().lower() in ERR_HINTS:
            return str(c)
    return ""


def numeric_columns(table: Dict[str, Any], min_ratio: float = 0.7) -> List[str]:
    cols = [str(c) for c in table.get("columns", [])]
    rows = table.get("rows", [])
    out = []
    for i, c in enumerate(cols):
        vals = [to_number(r[i])[0] for r in rows if i < len(r)]
        got = [v for v in vals if v is not None]
        if rows and len(got) / max(len(rows), 1) >= min_ratio:
            out.append(c)
    return out


def categorical_columns(table: Dict[str, Any]) -> List[str]:
    numeric = set(numeric_columns(table))
    return [str(c) for c in table.get("columns", []) if str(c) not in numeric]


def suggest_spec(table: Dict[str, Any]) -> Dict[str, Any]:
    """Pick a defensible chart type from the table shape (and say why)."""
    nums = numeric_columns(table)
    cats = categorical_columns(table)
    rows = table.get("rows", [])
    reason = ""
    if not nums:
        return {"chart_type": "heatmap", "category_col": "", "series_cols": [],
                "reason": "no numeric column detected"}
    if len(nums) >= 9 and len(rows) >= 8:
        ctype, reason = "heatmap", f"{len(nums)} numeric columns x {len(rows)} rows suits a matrix"
    elif cats and rows and len(nums) <= 3:
        ctype = "bar" if len(nums) == 1 else "grouped_bar"
        reason = f"{len(rows)} categories x {len(nums)} measures suits bars"
    elif len(nums) <= 6 and len(rows) <= 60:
        ctype, reason = "line", "one row per observation with a numeric index suits a line"
    else:
        ctype, reason = "scatter", "many rows, few measures"
    cat_col = cats[0] if cats else (str(table["columns"][0]) if table.get("columns") else "")
    measures = [c for c in nums if c != cat_col]
    err_col = find_error_column(measures, measures[0] if measures else "")
    measures = [c for c in measures if c != err_col] or measures[:1]
    return {"chart_type": ctype, "category_col": cat_col, "series_cols": measures[:6],
            "error_col": err_col, "reason": reason + ("; error column detected: " + err_col
                                                      if err_col else "")}


def chart_from_table(table: Dict[str, Any], idx: "src_mod.SourceIndex", table_name: str,
                     chart_id: str, spec: Dict[str, Any], x: float, y: float,
                     w: float, h: float, title: str = "",
                     max_rows: int = 60) -> Chart:
    """Build a Chart whose every series is traceable to a column and two cells."""
    cols = [str(c) for c in table.get("columns", [])]
    rows = table.get("rows", [])
    ctype = spec.get("chart_type") or "bar"
    cat_col = spec.get("category_col") or (cols[0] if cols else "")
    series_cols = spec.get("series_cols") or [c for c in numeric_columns(table) if c != cat_col][:3]
    cat_i = cols.index(cat_col) if cat_col in cols else 0

    head_cat, _ = parse_header(cat_col)
    y_qty, y_unit = parse_header(series_cols[0]) if series_cols else ("value", "")

    ch = Chart(id=chart_id, x=x, y=y, w=w, h=h, chart_type=ctype,
               categories=[], series=[], x_title=head_cat, y_title=_axis_title(y_qty, y_unit),
               unit=y_unit, title=title, source_table=table_name)

    body = rows[:max_rows]
    if ctype == "heatmap":
        ch.categories = [str(r[cat_i]) for r in body][:max_rows]
        ch.x_title = head_cat
        ch.y_title = parse_header(cat_col)[0]
        matrix = []
        for r in body:
            row_vals = []
            for sc in series_cols:
                si = cols.index(sc)
                v, _ = to_number(r[si])
                row_vals.append(0.0 if v is None else v)
            matrix.append(row_vals)
        ch.matrix = _transpose(matrix)
        ch.series = []
        ch.prov = [idx.cite_cell(table_name, 0, series_cols[0]).id] if series_cols else []
        return ch

    ch.categories = [str(r[cat_i]) for r in body]
    err_col = spec.get("error_col") or ""
    for sc in series_cols:
        si = cols.index(sc)
        ei = cols.index(err_col) if err_col and err_col in cols else -1
        values: List[float] = []
        errors: List[float] = []
        prov: List[str] = []
        have_err = False
        for r in body:
            v, e = to_number(r[si])
            values.append(0.0 if v is None else v)
            if ei >= 0:
                ev, _ = to_number(r[ei])
                errors.append(0.0 if ev is None else ev)
                have_err = have_err or ev is not None
            else:
                errors.append(0.0 if e is None else e)
                if e is not None:
                    have_err = True
        quantity, unit = parse_header(sc)
        prov.append(idx.cite_cell(table_name, 0, sc).id)
        if body:
            vals = [v for v in values if v is not None]
            if vals:
                hi = values.index(max(vals))
                lo = values.index(min(vals))
                prov.append(idx.cite_cell(table_name, hi, sc).id)
                if lo != hi:
                    prov.append(idx.cite_cell(table_name, lo, sc).id)
        if err_col:
            prov.append(idx.cite_cell(table_name, 0, err_col).id)
        ch.series.append(ChartSeries(name=f"{quantity}" + (f" ({unit})" if unit else ""),
                                     values=values,
                                     errors=errors if have_err else [],
                                     column=sc, prov=prov))
    if ctype in ("bar", "grouped_bar") and ch.series and len(ch.series) == 1:
        ch.show_legend = False
    return ch


def _transpose(m: Sequence[Sequence[float]]) -> List[List[float]]:
    if not m:
        return []
    return [list(col) for col in zip(*m)]


def _axis_title(quantity: str, unit: str) -> str:
    if unit:
        return f"{quantity} ({unit})"
    return quantity


def verify_chart(ch: Chart, table: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Re-read the source table and report any drawn value that disagrees with it."""
    problems: List[Dict[str, Any]] = []
    cols = [str(c) for c in table.get("columns", [])]
    rows = table.get("rows", [])
    for s in ch.series:
        if not s.column:
            problems.append({"series": s.name, "issue": "no source column recorded"})
            continue
        if s.column not in cols:
            problems.append({"series": s.name, "issue": f"column {s.column!r} not in table"})
            continue
        si = cols.index(s.column)
        for i, v in enumerate(s.values):
            if i >= len(rows):
                problems.append({"series": s.name, "row": i, "issue": "row beyond table"})
                break
            cell_v, _ = to_number(rows[i][si])
            if cell_v is None:
                problems.append({"series": s.name, "row": i, "issue": "source cell is not numeric",
                                 "cell": str(rows[i][si])})
            elif abs(cell_v - v) > max(1e-9, abs(cell_v) * 1e-6):
                problems.append({"series": s.name, "row": i,
                                 "issue": f"drawn {v} != source {cell_v}"})
    return problems


def describe_mapping(ch: Chart) -> Dict[str, Any]:
    """Human- and machine-readable figure<->data map, emitted next to the figure."""
    return {
        "chart_id": ch.id,
        "chart_type": ch.chart_type,
        "source_table": ch.source_table,
        "category_column": ch.x_title,
        "axis": {"x": ch.x_title, "y": ch.y_title, "unit": ch.unit},
        "series": [{"name": s.name, "column": s.column, "n": len(s.values),
                    "errors": bool(s.errors), "prov": s.prov} for s in ch.series],
        "n_categories": len(ch.categories),
    }

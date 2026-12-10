"""Command line entry point: ``python -m p2core <command>``.

Commands map onto the four things the Skill actually does, so the agent's transcript
shows a deliberate pipeline instead of one opaque script:

    probe    read the real case, list materials, harvest entities/relations, propose
             chart specs — writes probe.json + probe.md for the agent to *read*
    build    turn a scene spec (agent-authored) into SVG/PDF/PNG + result.json
    deck     turn a slide plan into a template-preserving PPTX + PDF previews
    verify   re-lint finished outputs and refresh result.json
    selftest render a demo scene that exercises every shape and relation kind

Everything is deterministic and re-runnable; no network calls, no model calls.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional, Sequence

from . import (charts, checks, compartments, contract, deck as deck_mod, extract,
               ir, layout, manifest, result as result_mod, sources, svgr)


# --------------------------------------------------------------------- helpers
def _ensure(path: str) -> str:
    os.makedirs(path, exist_ok=True)
    return path


def _rel(path: str, base: str) -> str:
    try:
        return os.path.relpath(path, base)
    except ValueError:
        return path


def load_spec(path: str) -> Dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def scene_from_spec(spec: Dict[str, Any]) -> ir.Scene:
    """Compile a spec into the IR.  Pure: no I/O, no run log."""
    run_decisions: List[str] = []
    scene = _scene_from_spec(spec, run_decisions)
    scene.meta.setdefault("layout_decisions", []).extend(run_decisions)
    return scene


def _scene_from_spec(spec: Dict[str, Any], run_decisions: List[str]) -> ir.Scene:
    canvas = spec.get("canvas", {})
    scene = ir.Scene(
        title=spec.get("title", ""),
        figure_id=spec.get("figure_id", "figure"),
        kind=spec.get("kind", "schematic"),
        w=float(canvas.get("w", 180)), h=float(canvas.get("h", 120)),
        dpi=int(canvas.get("dpi", 600)),
        background=canvas.get("background", "#FFFFFF"),
        meta=spec.get("meta", {}),
    )
    for nd in spec.get("nodes", []):
        nd = dict(nd)
        st = nd.pop("style", None)
        scene.nodes.append(ir.Node(style=ir.Style(**st) if st else ir.Style(), **nd))
    for ed in spec.get("edges", []):
        ed = dict(ed)
        st = ed.pop("style", None)
        scene.edges.append(ir.Edge(style=ir.Style(**st) if st else None, **ed))
    legend_specs = []
    for ld in spec.get("legends", []) + ([spec["legend"]] if "legend" in spec else []):
        ld = dict(ld)
        pos = ld.pop("position", "bottom-left")
        lg = ir.Legend(**ld)
        legend_specs.append((lg, pos))
    scene.legends = []
    for td in spec.get("texts", []):
        scene.texts.append(ir.TextBox(**td))
    for chd in spec.get("charts", []):
        chd = dict(chd)
        series = [ir.ChartSeries(**s) for s in chd.pop("series", [])]
        scene.charts.append(ir.Chart(series=series, **chd))
    scene.panels = spec.get("panels", [])
    raw_bands = spec.get("compartments") or []
    if raw_bands:
        scene.compartments = compartments.normalize_bands(raw_bands, scene.h)

    # layout intents
    lay = spec.get("layout") or {}
    if lay.get("columns") and scene.compartments:
        n = compartments.place(scene, lay["columns"],
                               pad_x=float(lay.get("pad_x", 8.0)),
                               col_gap=float(lay.get("col_gap", 10.0)),
                               rows_per_band=lay.get("rows_per_band"))
        placed_ids = {nid for col in lay["columns"] for nid in col}
        for node in scene.nodes:
            if node.id not in placed_ids:
                band = scene.band_of(node)
                if band is not None:
                    node.y = round(band["y"] + band["h"] / 2.0 - node.h / 2.0, 2)
        run_decisions.append(f"{n} node(s) placed into compartments")
    elif lay.get("stages"):
        layout.column_layout(scene, lay["stages"], float(lay.get("x0", 8)),
                            float(lay.get("y0", 10)), col_gap=float(lay.get("col_gap", 12)),
                            row_gap=float(lay.get("row_gap", 4)),
                            center_y=float(lay.get("center_y", scene.h / 2)))
    if lay.get("grid"):
        g = lay["grid"]
        layout.grid(scene, g["ids"], float(g.get("x0", 8)), float(g.get("y0", 10)),
                    int(g.get("cols", 3)))
    for n in scene.nodes:
        if lay.get("fit", True):
            layout.fit_node(n, max_w=lay.get("max_w", 0) or 0)
    for lg, pos in legend_specs:
        layout.place_legend(scene, lg, pos)
        scene.legends.append(lg)
    return scene


# ----------------------------------------------------------------------- probe
def cmd_probe(args: argparse.Namespace) -> int:
    case = contract.load_case(args.input)
    idx = sources.SourceIndex.from_case(case)
    out_dir = _ensure(args.out)

    entity_pool: List[extract.Entity] = []
    relation_pool: List[extract.Relation] = []
    unresolved: List[str] = []
    captions: List[Dict[str, Any]] = []
    for name, text in idx.raw_text.items():
        ents = extract.find_entities(text)
        rels, unres = extract.find_relations(contract.iter_sentences(text), ents)
        entity_pool.extend(ents)
        relation_pool.extend(rels)
        unresolved.extend(f"{name}: {u}" for u in unres)
        for c in extract.find_figure_captions(text):
            captions.append({"doc": name, "label": c.label, "page": c.page,
                             "text": c.text[:600], "sentence": c.sentence})

    tables: List[Dict[str, Any]] = []
    for name, tbl in idx.tables.items():
        spec = charts.suggest_spec(tbl)
        tables.append({"name": name, "columns": tbl.get("columns", []),
                       "rows": tbl.get("n", 0),
                       "numeric_columns": charts.numeric_columns(tbl),
                       "categorical_columns": charts.categorical_columns(tbl),
                       "sample": tbl.get("rows", [])[:6],
                       "suggested_chart": spec})
    probe = {
        "case_id": case.case_id,
        "input_dir": case.input_dir,
        "contract_source": case.contract_source,
        "output_contract": case.output_contract,
        "constraints": case.constraints,
        "task_md_excerpt": case.task_md[:4000],
        "materials": [{"name": m.name, "kind": m.kind, "bytes": m.bytes,
                       "role": m.role, "exists": m.exists} for m in case.materials],
        "documents_read": list(idx.docs),
        "tables": tables,
        "entities": extract.entity_table(entity_pool, 40),
        "relations": [
            {"subject": r.subject, "predicate": r.predicate, "object": r.object,
             "kind": r.kind, "negated": r.negated, "sentence_index": r.sentence_index,
             "sentence": r.sentence[:400]}
            for r in relation_pool[:60]
        ],
        "relation_conflicts": extract.conflicts(relation_pool),
        "figure_captions": captions[:12],
        "compartments_mentioned": extract.find_compartments(
            " \n".join(idx.raw_text.values())),
        "unresolved": unresolved[:40],
        "source_warnings": idx.warnings,
        "case_warnings": case.warnings,
    }
    contract.write_json(os.path.join(out_dir, "probe.json"), probe)
    with open(os.path.join(out_dir, "probe.md"), "w", encoding="utf-8") as fh:
        fh.write(_probe_md(probe))
    print(json.dumps({"ok": True, "probe": os.path.join(out_dir, "probe.json"),
                      "materials": len(case.materials), "documents_read": len(idx.docs),
                      "tables": len(tables), "relations": len(relation_pool),
                      "unresolved": len(unresolved)}, ensure_ascii=False))
    return 0


def _probe_md(p: Dict[str, Any]) -> str:
    L = [f"# case {p['case_id']}", "",
         f"- input: `{p['input_dir']}`",
         f"- contract source: **{p['contract_source']}**",
         f"- materials: {len(p['materials'])}", ""]
    if p["materials"]:
        L += ["## materials", "", "| name | kind | bytes | role | readable |", "|---|---|---|---|---|"]
        for m in p["materials"]:
            L.append(f"| {m['name']} | {m['kind']} | {m['bytes']} | {m['role']} | {m['exists']} |")
        L.append("")
    if p.get("figure_captions"):
        L += ["## figure captions found", "",
              "| figure | page | caption (first 200 chars) |", "|---|---|---|"]
        for c in p["figure_captions"]:
            txt = (c["text"] or "").replace("|", "/").replace("\n", " ")[:200]
            L.append(f"| {c['label']} | {c.get('page') or '-'} | {txt} |")
        L.append("")
    if p.get("compartments_mentioned"):
        L += ["## compartments the text mentions", "",
              ", ".join(p["compartments_mentioned"]), "",
              "These become the horizontal bands of the figure; put each entity in the "
              "band the sentence says it belongs to.", ""]
    if p["tables"]:
        L += ["## tables", ""]
        for t in p["tables"]:
            L.append(f"### {t['name']} — {t['rows']} rows")
            L.append(f"- columns: {', '.join(str(c) for c in t['columns'])}")
            L.append(f"- numeric: {', '.join(t['numeric_columns'])}")
            L.append(f"- suggested: **{t['suggested_chart']['chart_type']}** "
                     f"({t['suggested_chart']['reason']}) cat=`{t['suggested_chart']['category_col']}` "
                     f"series={t['suggested_chart']['series_cols']}")
            L.append("")
    if p["entities"]:
        L += ["## candidate entities", "",
              ", ".join(f"{e['name']}({e['mentions']})" for e in p["entities"][:30]), ""]
    if p["relations"]:
        L += ["## candidate relations (verb-derived, each keeps its sentence)", "",
              "| subject | predicate | object | kind | negated | sentence |",
              "|---|---|---|---|---|---|"]
        for r in p["relations"][:30]:
            L.append(f"| {r['subject']} | {r['predicate']} | {r['object']} | {r['kind']} | "
                     f"{r['negated']} | {r['sentence'][:90].replace('|', '/')} |")
        L.append("")
    if p["relation_conflicts"]:
        L += ["## conflicts flagged (do not silently pick one)", ""]
        for c in p["relation_conflicts"]:
            L.append(f"- **{c['pair']}**: {c['issue']} — {c['sentences'][:200]}")
        L.append("")
    if p["unresolved"]:
        L += ["## unresolved (relation verb without two ends — no edge drawn)", ""]
        L += [f"- {u}" for u in p["unresolved"][:20]]
        L.append("")
    if p["source_warnings"]:
        L += ["## source warnings", ""] + [f"- {w}" for w in p["source_warnings"]]
    L += ["", "## output contract", "", "```json",
          json.dumps(p["output_contract"], ensure_ascii=False, indent=2), "```", ""]
    return "\n".join(L)




def _resolve_symbolic_prov(scene: ir.Scene, idx: "sources.SourceIndex") -> Dict[str, str]:
    """Turn ``quote:...`` / ``cell:...`` provenance into real locator ids.

    A spec written by hand does not know the registry ids yet, and hard-coding ``p3``
    would break the moment the probe order changes.  These two prefixes let the spec cite
    the evidence directly and have the engine verify it:

        "prov": ["quote:TLR4 recruits MYD88"]        # must appear in the source text
        "prov": ["cell:fig3_data.csv:0:expression"]  # must exist in that table
    """
    out: Dict[str, str] = {}
    docs = list(idx.raw_text)
    for obj in [*scene.nodes, *scene.edges, *scene.texts, *scene.charts, *scene.legends]:
        prov = []
        for entry in getattr(obj, "prov", []) or []:
            if not isinstance(entry, str):
                continue
            if entry.startswith("quote:"):
                body = entry[6:]
                doc = docs[0] if len(docs) == 1 else ""
                if "#" in body and body.split("#", 1)[0] in idx.raw_text:
                    doc, body = body.split("#", 1)
                if not doc:
                    out[entry] = ""
                    continue
                loc = idx.cite_text(doc, body)
                prov.append(loc.id)
                out[entry] = loc.id
            elif entry.startswith("cell:"):
                parts = entry[5:].split(":")
                if len(parts) == 3:
                    table, row, col = parts[0], parts[1], ":".join(parts[2:])
                    try:
                        loc = idx.cite_cell(table, int(row), col)
                    except Exception:
                        continue
                    prov.append(loc.id)
                    out[entry] = loc.id
            else:
                prov.append(entry)
        setattr(obj, "prov", prov)
    return out

# ----------------------------------------------------------------------- build
def cmd_build(args: argparse.Namespace) -> int:
    case = contract.load_case(args.input)
    idx = sources.SourceIndex.from_case(case)
    out_dir = _ensure(args.out)
    work = _ensure(args.work)
    run = result_mod.RunLog()
    gaps: List[str] = []
    uncertainty: List[Dict[str, str]] = []

    if args.auto or not args.spec:
        spec = _auto_spec(case, idx)
        run.decide("auto-derived scene", "no scene spec supplied; built from the material shape")
        contract.write_json(os.path.join(work, "spec.auto.json"), spec)
    else:
        spec = load_spec(args.spec)
        run.decide("agent-authored scene spec", f"read from {args.spec}")
    run.step("load_case", case_id=case.case_id, materials=len(case.materials))

    scene = scene_from_spec(spec)
    if (spec.get("canvas") or {}).get("auto_grow", True):
        w0, h0 = scene.w, scene.h
        w1, h1 = layout.fit_canvas(scene)
        if (w1, h1) != (w0, h0):
            run.decide(f"canvas grown to {w1}x{h1} mm",
                       "content exceeded the nominal 180x120 mm artboard; growing keeps "
                       "the >=6 pt label floor instead of shrinking text")
    hidden = compartments.unlabeled(scene)
    if hidden:
        run.decide(f"band label(s) omitted for want of room: {', '.join(hidden)}",
                   "a rotated label needs >=15 mm of band height; the caption names the "
                   "band instead of printing it into its neighbour")
    hidden = compartments.unlabeled(scene)
    if hidden:
        run.decide(f"band label(s) omitted for want of room: {', '.join(hidden)}",
                   "a rotated label needs >=15 mm of band height; the caption names the "
                   "band instead of printing it into its neighbour")
    loops = layout.route_feedback(scene)
    if loops:
        run.decide(f"{loops} feedback relation(s) routed as a loop",
                   "a backward edge sharing a segment with a forward edge would hide "
                   "one of the two heads")
    moved = layout.route_avoid(scene)
    if moved:
        run.decide(f"{moved} relation(s) re-routed around boxes",
                   "a straight segment would have cut through an unrelated entity")
    run.step("compile_scene", nodes=len(scene.nodes), edges=len(scene.edges),
             charts=len(scene.charts))

    findings = checks.lint_scene(scene) + checks.lint_text_fonts(scene)
    for msg in compartments.audit(scene):
        findings.append({"code": "C020", "severity": "error", "where": "compartments",
                         "message": msg,
                         "fix": "move the node into its band, or correct its compartment"})
    fixed = checks.apply_autofixes(scene, findings)
    if fixed:
        run.step("autofix", applied=fixed)
        findings = checks.lint_scene(scene) + checks.lint_text_fonts(scene)

    symbolic = _resolve_symbolic_prov(scene, idx)
    if symbolic:
        run.step("resolve symbolic provenance", resolved=len([v for v in symbolic.values() if v]))

    # bind provenance: drop ids that do not exist, report the rest
    known = set(idx.locators)
    for obj in [*scene.nodes, *scene.edges, *scene.texts, *scene.charts, *scene.legends]:
        bad = [p for p in getattr(obj, "prov", []) if p not in known]
        if bad:
            gaps.append(f"{obj.id}: provenance ids not in registry: {bad}")
            setattr(obj, "prov", [p for p in getattr(obj, "prov", []) if p in known])
    unverified = [l.id for l in idx.locators.values() if not l.verified]
    for uid in unverified:
        obj_ids = [o.id for o in [*scene.nodes, *scene.edges, *scene.texts, *scene.charts]
                   if uid in getattr(o, "prov", [])]
        if obj_ids:
            uncertainty.append({"locator": uid, "elements": ", ".join(obj_ids),
                                "issue": "quoted evidence not found verbatim in the source"})

    # render
    formats = [f.lower() for f in (spec.get("outputs") or ["svg", "pdf", "png"])]
    base = os.path.join(out_dir, spec.get("basename") or "figure")
    artifacts: List[Dict[str, Any]] = []
    svg_path = base + ".svg"
    svgr.render_svg(scene, svg_path)
    artifacts.append(result_mod.file_entry(svg_path, "editable_source", format="svg",
                                           text_as_text=True, layers=scene.layer_ids()))
    run.step("render_svg", path=_rel(svg_path, out_dir))

    rendered: Dict[str, str] = {}
    if any(f in formats for f in ("pdf", "png")):
        try:
            rendered = ir_mod_render(scene, base, [f for f in formats if f in ("pdf", "png")])
            for fmt, path in rendered.items():
                artifacts.append(result_mod.file_entry(
                    path, "export", format=fmt,
                    dpi=scene.dpi if fmt == "png" else None,
                    size_mm=[scene.w, scene.h]))
            run.step("render_export", formats=sorted(rendered))
        except Exception as exc:
            gaps.append(f"vector export unavailable: {exc}")
            run.step("render_export_failed", error=str(exc))

    contract.write_json(os.path.join(out_dir, "figure.ir.json"), scene.to_dict())
    artifacts.append(result_mod.file_entry(os.path.join(out_dir, "figure.ir.json"),
                                           "intermediate", format="json"))

    renderer = "matplotlib" if rendered else "svg-only"
    shapes_out = [{"path": a["path"], "role": a.get("role"), "format": a.get("format"),
                   "bytes": a.get("bytes")} for a in artifacts]
    pack = manifest.build(scene, idx, [], renderer, shapes_out)
    el_csv = os.path.join(out_dir, "elements.csv")
    manifest.write_csv(pack["elements"], el_csv)
    pack_path = os.path.join(out_dir, "evidence_map.json")
    contract.write_json(pack_path, pack)
    artifacts.append(result_mod.file_entry(el_csv, "record", format="csv",
                                           rows=len(pack["elements"])))
    artifacts.append(result_mod.file_entry(pack_path, "record", format="json"))
    run.step("write_review_pack", elements=pack["counts"]["total"],
             unverified=len(pack["coverage"]["unverified_elements"]))

    chart_maps = [charts.describe_mapping(c) for c in scene.charts]
    for c in scene.charts:
        if c.source_table and c.source_table in idx.tables:
            mism = charts.verify_chart(c, idx.tables[c.source_table])
            if mism:
                uncertainty.append({"chart": c.id, "issue": "chart/data mismatch",
                                    "detail": mism[:10]})

    res = result_mod.assemble(case, run, artifacts, findings, idx, gaps, uncertainty,
                             extra={"figure": scene.summary(),
                                    "chart_mapping": chart_maps,
                                    "provenance": scene.provenance_map(),
                                    "review_pack": {
                                        "elements_csv": "elements.csv",
                                        "evidence_map": "evidence_map.json",
                                        "counts": pack["counts"],
                                        "coverage": pack["coverage"],
                                        "renderer": renderer}})
    res_path = result_mod.write(out_dir, res)
    print(json.dumps({"ok": res["status"] != "blocked", "status": res["status"],
                      "result": res_path, "errors": res["checks"]["by_severity"]["error"],
                      "warnings": res["checks"]["by_severity"]["warn"],
                      "outputs": [a["path"] for a in artifacts]}, ensure_ascii=False))
    return 0 if res["status"] != "blocked" else 2


def ir_mod_render(scene: ir.Scene, base: str, formats: Sequence[str]) -> Dict[str, str]:
    from . import mplr
    return mplr.render(scene, base, formats)


def _auto_spec(case: "contract.Case", idx: "sources.SourceIndex") -> Dict[str, Any]:
    """A defensible figure when no spec is supplied: real data first, prose second."""
    spec: Dict[str, Any] = {"figure_id": "figure", "title": case.case_id,
                            "canvas": {"w": 180, "h": 120, "dpi": 600},
                            "nodes": [], "edges": [], "texts": [], "charts": []}
    if idx.tables:
        name = next(iter(idx.tables))
        tbl = idx.tables[name]
        s = charts.suggest_spec(tbl)
        ch = charts.chart_from_table(tbl, idx, name, "chart-1", s, 18, 18, 140, 78,
                                     title=f"{name}")
        spec["charts"] = [ch.__dict__ if hasattr(ch, "__dict__") else ch]
        spec["charts"] = [_chart_dict(ch)]
        spec["kind"] = "chart"
        spec["nodes"] = []
        spec["texts"] = [{"id": "cap", "x": 18, "y": 100, "w": 140, "h": 8,
                          "text": f"Source: {name} ({tbl.get('n', 0)} rows). "
                                  f"Values plotted directly from the table.",
                          "kind": "caption", "font_size": 7.0}]
        return spec
    entities = []
    tagged = []
    for doc, text in idx.raw_text.items():
        ents = extract.find_entities(text)
        rels, _ = extract.find_relations(contract.iter_sentences(text), ents)
        entities.extend(ents)
        tagged.extend((r, doc) for r in rels)
    if tagged:
        return _graph_spec(entities, tagged, case.case_id, idx)
    return {"figure_id": "figure", "title": case.case_id,
            "canvas": {"w": 180, "h": 120}, "nodes": [], "edges": [],
            "texts": [{"id": "note", "x": 10, "y": 20, "w": 160, "h": 20,
                       "text": "No readable material produced entities or relations; "
                               "figure not generated (see result.json gaps).",
                       "kind": "annotation", "font_size": 9.0}]}


def _chart_dict(ch: "ir.Chart") -> Dict[str, Any]:
    return {"id": ch.id, "x": ch.x, "y": ch.y, "w": ch.w, "h": ch.h,
            "chart_type": ch.chart_type, "categories": ch.categories,
            "series": [{"name": s.name, "values": s.values, "errors": s.errors,
                        "column": s.column, "prov": s.prov} for s in ch.series],
            "x_title": ch.x_title, "y_title": ch.y_title, "unit": ch.unit,
            "title": ch.title, "show_legend": ch.show_legend,
            "source_table": ch.source_table, "matrix": ch.matrix, "prov": ch.prov}


def _graph_spec(entities: Sequence["extract.Entity"], tagged: Sequence[Any],
                title: str, idx: Optional["sources.SourceIndex"] = None) -> Dict[str, Any]:
    """Layered graph: rank by longest path from the sources, then column layout."""
    relations = [r for r, _doc in tagged]
    used = {r.subject for r in relations} | {r.object for r in relations}
    # Several documents mention the same entity, and a multi-page PDF repeats it on
    # every page: de-duplicate by name while keeping the order of first mention.
    names: List[str] = []
    seen_nm = set()
    for e in entities:
        if e.name in used and e.name not in seen_nm:
            seen_nm.add(e.name)
            names.append(e.name)
    if not names:
        names = sorted(used)[:18]
    names = names[:18]
    edges = [r for r in relations if r.subject in names and r.object in names]
    indeg = {n: 0 for n in names}
    for r in edges:
        indeg[r.object] = indeg.get(r.object, 0) + 1
    rank = {n: 0 for n in names}
    for _ in range(len(names)):
        changed = False
        for r in edges:
            if rank.get(r.object, 0) < rank.get(r.subject, 0) + 1 and rank[r.subject] < 6:
                rank[r.object] = rank[r.subject] + 1
                changed = True
        if not changed:
            break
    stages: Dict[int, List[str]] = {}
    for n in names:
        stages.setdefault(min(rank[n], 5), []).append(n)
    ordered: List[List[str]] = []
    placed: set = set()
    for k in sorted(stages):
        col = [n for n in stages[k] if n not in placed]
        placed.update(col)
        if col:
            ordered.append(col)
    if not ordered:
        ordered = [list(names)]
    node_prov: Dict[str, List[str]] = {nm: [] for nm in names}
    edge_prov: List[List[str]] = []
    edge_prov = []
    for r, doc in tagged:
        if r.subject not in node_prov or r.object not in node_prov:
            edge_prov.append([])
            continue
        if idx is None:
            edge_prov.append([])
            continue
        loc = idx.cite_text(doc, r.sentence)
        for nm in (r.subject, r.object):
            if loc.id not in node_prov.get(nm, []):
                node_prov.setdefault(nm, []).append(loc.id)
        edge_prov.append([loc.id])
    nodes = [{"id": f"n{i}", "label": nm, "role": "entity", "x": 0, "y": 0,
              "w": 26, "h": 10, "shape": "roundrect",
              "prov": node_prov.get(nm, [])} for i, nm in enumerate(names)]
    id_of = {nm: f"n{i}" for i, nm in enumerate(names)}
    edge_specs = []
    for i, r in enumerate(edges):
        prov = edge_prov[i] if i < len(edge_prov) else []
        edge_specs.append({"id": f"e{i}", "frm": id_of[r.subject], "to": id_of[r.object],
                           "kind": r.kind, "prov": prov, "label": ""})
    return {"figure_id": "figure", "title": title, "kind": "mechanism",
            "canvas": {"w": 180, "h": 120, "dpi": 600},
            "nodes": nodes, "edges": edge_specs,
            "layout": {"stages": [[id_of[n] for n in st] for st in ordered],
                       "x0": 8, "y0": 12, "col_gap": 14, "row_gap": 6},
            "legend": {"id": "legend-1", "title": "Relations",
                       "position": "bottom-left",
                       "items": [{"kind": k, "text": ir.RELATION_KINDS[k]["label"]}
                                 for k in sorted({e["kind"] for e in edge_specs})]},
            "texts": [{"id": "cap", "x": 8, "y": 108, "w": 160, "h": 8,
                       "text": "Relations extracted from the source text; "
                               "each arrow keeps the sentence it came from.",
                       "kind": "caption", "font_size": 7.0}]}


# ------------------------------------------------------------------------ deck
def cmd_deck(args: argparse.Namespace) -> int:
    case = contract.load_case(args.input)
    idx = sources.SourceIndex.from_case(case)
    out_dir = _ensure(args.out)
    run = result_mod.RunLog()
    gaps: List[str] = []
    plan_doc = load_spec(args.plan)
    plan = plan_doc.get("slides") or plan_doc
    template = plan_doc.get("template") or args.template or ""
    constraints = plan_doc.get("constraints") or {}

    findings = checks.lint_deck(plan, constraints.get("slide_count"))
    pptx_path = os.path.join(out_dir, plan_doc.get("basename", "deck") + ".pptx")
    res = deck_mod.build(plan, pptx_path, template=template or None,
                         meta={"evidence": {l.id: l.as_dict() for l in idx.locators.values()}},
                         figure_dir=args.figures or out_dir, render=not args.no_render)
    run.step("build_deck", slides=res.slides, pdf=bool(res.pdf))
    for note in res.info:
        run.decide(note, "normal build condition, not a defect")
    for note in res.info:
        run.decide(note, "normal build condition, not a defect")
    try:
        findings = findings + deck_mod.audit_pptx(pptx_path, constraints.get("slide_count"))
    except Exception as exc:
        gaps.append(f"post-export audit unavailable: {exc}")
    if res.warnings:
        gaps.extend(res.warnings)

    artifacts = [result_mod.file_entry(pptx_path, "editable_source", format="pptx",
                                       slides=res.slides, template=template or "generated")]
    if res.pdf:
        artifacts.append(result_mod.file_entry(res.pdf, "export", format="pdf"))
    for p in res.png_previews:
        artifacts.append(result_mod.file_entry(p, "preview", format="png"))

    ev_map = {"case_id": case.case_id,
              "slides": [{"id": s.get("id"), "title": s.get("title"),
                          "claim": s.get("claim"), "figure": s.get("figure"),
                          "evidence": [idx.locators[i].as_dict() for i in
                                       (s.get("evidence") or []) if i in idx.locators],
                          "missing_evidence": [i for i in (s.get("evidence") or [])
                                               if i not in idx.locators]}
                         for s in plan]}
    contract.write_json(os.path.join(out_dir, "evidence_map.json"), ev_map)
    artifacts.append(result_mod.file_entry(os.path.join(out_dir, "evidence_map.json"),
                                           "record", format="json"))
    outline = os.path.join(out_dir, "outline.md")
    with open(outline, "w", encoding="utf-8") as fh:
        fh.write(deck_mod.plan_to_markdown(plan, plan_doc.get("title", case.case_id)))
    artifacts.append(result_mod.file_entry(outline, "document", format="md"))

    r = result_mod.assemble(case, run, artifacts, findings, idx, gaps, (),
                            extra={"deck": {"slides": res.slides,
                                            "template": template or "generated"}})
    path = result_mod.write(out_dir, r)
    print(json.dumps({"ok": r["status"] != "blocked", "status": r["status"],
                      "result": path, "slides": res.slides,
                      "pdf": bool(res.pdf), "warnings": findings[:5]}, ensure_ascii=False))
    return 0 if r["status"] != "blocked" else 2


# ---------------------------------------------------------------------- verify
def cmd_verify(args: argparse.Namespace) -> int:
    out_dir = args.out
    rj = os.path.join(out_dir, "result.json")
    data = contract.read_json(rj, {})
    if not data:
        print(json.dumps({"ok": False, "error": f"no result.json in {out_dir}"}))
        return 2
    issues = []
    for art in data.get("outputs", []):
        p = os.path.join(out_dir, art.get("path", ""))
        if art.get("exists") and not os.path.exists(p):
            issues.append(f"declared output missing on disk: {art.get('path')}")
    if data.get("status") == "success" and issues:
        data["status"] = "partial"
    data["verify"] = {"at": result_mod.now(), "issues": issues}
    contract.write_json(rj, data)
    print(json.dumps({"ok": not issues, "issues": issues, "status": data.get("status")},
                     ensure_ascii=False))
    return 0 if not issues else 1


# -------------------------------------------------------------------- selftest
def cmd_selftest(args: argparse.Namespace) -> int:
    """Render a demo that exercises every shape and relation kind, then lint it."""
    out = _ensure(args.out)
    scene = ir.Scene(title="p2core selftest", figure_id="selftest", w=210, h=124, dpi=150)
    kinds = list(ir.RELATION_KINDS)
    names = ["Input", "Mediator", "Output", "Complex", "Process", "Measured"]
    shapes = ["rect", "roundrect", "ellipse", "diamond", "hexagon", "pill"]
    roles = ["upstream", "process", "downstream", "complex", "entity", "measured"]
    for i, (nm, sh, ro) in enumerate(zip(names, shapes, roles)):
        scene.nodes.append(ir.Node(id=f"n{i}", x=0, y=0, w=26, h=11, label=nm,
                                   sublabel=f"{sh}", shape=sh, role=ro,
                                   prov=["x"]))
    layout.column_layout(scene, [[f"n{i}"] for i in range(len(names))], 6, 12,
                         col_gap=6, center_y=45)
    for i, k in enumerate(kinds[:len(names) - 1]):
        scene.edges.append(ir.Edge(id=f"e{i}", frm=f"n{i}", to=f"n{i+1}", kind=k,
                                   prov=["x"]))
    layout.connect(scene, [])
    ch = ir.Chart(id="chart-1", x=10, y=74, w=80, h=42, chart_type="bar",
                  categories=["Ctrl", "LPS", "LPS+Drug"],
                  series=[ir.ChartSeries(name="expression (TPM)", values=[1.0, 4.2, 2.1],
                                         errors=[0.1, 0.5, 0.3], column="expression",
                                         prov=["x"])],
                  x_title="condition", y_title="expression (TPM)", title="demo")
    scene.charts.append(ch)
    layout.auto_legend(scene, [e.kind for e in scene.edges], title="Relations",
                       labels={k: ir.RELATION_KINDS[k]["label"] for k in kinds})
    findings = checks.lint_scene(scene)
    svg = os.path.join(out, "selftest.svg")
    svgr.render_svg(scene, svg)
    outs = {"svg": svg}
    try:
        from . import mplr
        outs.update(mplr.render(scene, os.path.join(out, "selftest"), ["pdf", "png"]))
    except Exception as exc:
        outs["render_error"] = str(exc)
    rep = checks.summarize(findings)
    contract.write_json(os.path.join(out, "selftest-report.json"), rep)
    print(json.dumps({"ok": rep["ok"], "checks": rep["by_severity"], "outputs": outs},
                     ensure_ascii=False))
    return 0 if rep["ok"] else 1


# ------------------------------------------------------------------------ main
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="p2core", description=__doc__)
    p.add_argument("--version", action="version", version="p2core 2.0.0")
    sub = p.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("probe", help="read the case and propose a plan")
    pr.add_argument("--input", default="/input")
    pr.add_argument("--out", default="/app/work")
    pr.set_defaults(func=cmd_probe)

    bd = sub.add_parser("build", help="scene spec -> svg/pdf/png + result.json")
    bd.add_argument("--input", default="/input")
    bd.add_argument("--spec", default="")
    bd.add_argument("--auto", action="store_true")
    bd.add_argument("--out", default="/app/output")
    bd.add_argument("--work", default="/app/work")
    bd.set_defaults(func=cmd_build)

    dk = sub.add_parser("deck", help="slide plan -> pptx (+pdf) + evidence map")
    dk.add_argument("--input", default="/input")
    dk.add_argument("--plan", required=True)
    dk.add_argument("--template", default="")
    dk.add_argument("--figures", default="")
    dk.add_argument("--out", default="/app/output")
    dk.add_argument("--work", default="/app/work")
    dk.add_argument("--no-render", action="store_true")
    dk.set_defaults(func=cmd_deck)

    vf = sub.add_parser("verify", help="re-check declared outputs")
    vf.add_argument("--out", default="/app/output")
    vf.set_defaults(func=cmd_verify)

    st = sub.add_parser("selftest", help="render a demo scene and lint it")
    st.add_argument("--out", default="/tmp/p2core-selftest")
    st.set_defaults(func=cmd_selftest)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:  # keep the trace short and honest
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"},
                         ensure_ascii=False), file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())

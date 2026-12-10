---
name: apparatus-and-technical-route
description: >
  Draw an experimental apparatus, a workflow, or a technical route from the case's protocol text: stages left to right, apparatus blocks with their inputs and readouts, decision points as diamonds. Use for setup diagrams, pipelines, and study-design flows.
  Authoring target: 实验装置与技术路线图 (apparatus_and_technical_route). Runs offline and
  deterministically; figures are compiled from a JSON scene IR, slides from a JSON
  plan, and every element keeps a locator back to the source material.
license: MIT
---

# 实验装置与技术路线图

## What this skill is for

The case hands you material (a paper, a table, a protocol, a template) and asks for
a figure that a reviewer can trust. The failure this skill
exists to prevent is the confident-looking output nobody can check:

* an entity, a number or a unit that is not in the source;
* a legend that disagrees with what was drawn;
* an arrow whose direction or polarity is wrong;
* a bitmap where an editable vector was required, or text that cannot be re-typed.

Everything below is built around one rule: **the artefact and its evidence are
produced together, by the same run.**

## When to use it

Use it when the working directory contains a case input (`case.json`, `task.md`,
material files) and the work order names `apparatus_and_technical_route` or asks for
a schematic, pathway, apparatus route, chart or graphical abstract.

Do not use it for: statistical testing, or writing the manuscript.

## Runtime contract (what the evaluator gives you)

| Path | Meaning |
|---|---|
| `/input/case.json` | the original case: `case_id`, `materials`, `output_contract` |
| `/input/task.md` | the task statement |
| `/input/<materials>` | the real files — read these, never the labels |
| `/app/work` | scratch space, yours |
| `/app/output` | final artefacts **and** `result.json` |
| `/skills/apparatus-and-technical-route` | this skill, installed by the harness |

Budget: 64 model requests, 900 s, 16384 tokens per response. Save an honest partial
result early and improve it — a broken run with no `result.json` scores zero.

## Procedure

### 0. Check the toolchain once

```bash
python -c "import matplotlib; print(matplotlib.__version__)"
```

Figures work without matplotlib — you still get the editable SVG — but the
PDF/PNG export needs it. If the import fails, install it once
(`pip install matplotlib`) before building rather than shipping a source file
with no printable export. The deck pipeline needs `python-pptx`; the PDF preview
needs an office renderer, and its absence is reported as a gap, not hidden.

### 1. Read the contract before drawing anything

```bash
python scripts/run.py probe --input /input --out /app/work
```

This writes `probe.json` and `probe.md`. Read `probe.md` first: it lists the
materials that actually parsed, the tables with their columns and a suggested
chart type, the entity and relation
candidates with the sentence behind each, and anything that could not be resolved.
If a material is listed as unreadable, say so — do not substitute a plausible one.

### 2. Write the scene spec

Author `/app/work/spec.json` by hand, from what
`probe.md` shows. Keep the spec small and explicit —
it is also the artefact that makes your reasoning auditable.

```json
                {
          "title": "Sample -> acquisition -> analysis",
          "figure_id": "figure01",
          "canvas": {
            "w": 200,
            "h": 90,
            "dpi": 600
          },
          "nodes": [
            {
              "id": "n1",
              "label": "Sample prep",
              "sublabel": "4 C, 12 h",
              "role": "process",
              "shape": "hexagon",
              "w": 30,
              "h": 14,
              "x": 0,
              "y": 0,
              "prov": [
                "quote:Cells were lysed at 4 C for 12 h"
              ]
            },
            {
              "id": "n2",
              "label": "Acquisition",
              "sublabel": "300 kV",
              "role": "process",
              "shape": "hexagon",
              "w": 30,
              "h": 14,
              "x": 0,
              "y": 0,
              "prov": [
                "quote:Images were acquired at 300 kV"
              ]
            },
            {
              "id": "n3",
              "label": "Analysis",
              "role": "measured",
              "shape": "pill",
              "w": 30,
              "h": 14,
              "x": 0,
              "y": 0,
              "prov": [
                "quote:Particle sizes were analysed with ImageJ"
              ]
            }
          ],
          "edges": [
            {
              "id": "e1",
              "frm": "n1",
              "to": "n2",
              "kind": "flow",
              "prov": [
                "quote:Images were acquired at 300 kV"
              ]
            },
            {
              "id": "e2",
              "frm": "n2",
              "to": "n3",
              "kind": "sequence",
              "prov": [
                "quote:Particle sizes were analysed with ImageJ"
              ]
            }
          ],
          "layout": {
            "stages": [
              [
                "n1"
              ],
              [
                "n2"
              ],
              [
                "n3"
              ]
            ],
            "x0": 10,
            "y0": 20,
            "col_gap": 20,
            "center_y": 40
          }
        }
```

Every `prov` entry is a locator id from `probe.json`. If you cannot point at a
sentence or a cell, the element is still allowed, but it must be listed in
`uncertainty` — that is the honest way to include a judgement call.

#### Where the entity sits is part of the claim

If `probe.md` lists compartments, the material is telling you *where* things are,
and a receptor drawn in the cytosol states something the paper did not say. Declare
the bands and place each node in the band its sentence names:

```json
"compartments": [
  {"id": "ec",  "label": "Extracellular",  "style": "band",     "y": 6,  "h": 20},
  {"id": "mem", "label": "Plasma membrane", "style": "membrane", "y": 26, "h": 8},
  {"id": "cyt", "label": "Cytosol",         "style": "band",     "y": 34, "h": 36},
  {"id": "nuc", "label": "Nucleus",         "style": "band",     "y": 70, "h": 38}
],
"nodes": [{"id": "n2", "label": "TLR4", "compartment": "mem", "w": 24, "h": 12}],
"layout": {"columns": [["n1"], ["n2"], ["n3"]], "col_gap": 5}
```

* `style: "membrane"` draws the bilayer as two lines; a node in that band is
  centred on the membrane, because a transmembrane protein is *supposed* to
  overhang both sides.
* `columns` is upstream-to-downstream order. Nodes that share a column and a band
  stack inside the band instead of landing on top of each other.
* A relation pointing backwards is routed as a loop automatically — do not try to
  fake a feedback arc with manual waypoints.
* Leave `compartment` off when the material never says where the entity lives. A
  guessed compartment is worse than an absent one.

### 3. Build

```bash
python scripts/run.py build --input /input --spec <WORK>/spec.json \
    --out /app/output --work /app/work
```

The build lints, auto-repairs what is deterministic, renders, and writes
`result.json`. Read the printed summary: `errors` must be 0 before you continue.

### 4. Fix what the linter found, then rebuild

Each finding has a `fix` field. The common ones and their real cause:

| Code | Meaning | What to do |
|---|---|---|
| `C003` | label taller than its box | widen the node, shorten the label, or grow the canvas |
| `C008` | legend disagrees with drawn relations | regenerate the legend from the scene |
| `C002` | boxes overlap | let `layout.column_layout` place them |
| `C001` | element outside the canvas | grow the canvas; do not shrink the font |
| `C011` | relation without provenance | cite the sentence, or drop the arrow |

### 5. Look at the render, then finish

Open `figure.pdf` (or `figure.png`). Check: does any label touch a border, does a line cut through a box, is the legend clear of the data?

```bash
python scripts/run.py verify --out /app/output
```

`verify` re-reads `result.json` and confirms every declared artefact exists. It
exits non-zero if one does not.

## Output contract

| File | Role |
|---|---|
| `figure.svg` | editable source: text stays text, layers stay groups |
| `elements.csv` | one row per entity/arrow/legend entry, with its sentence and page |
| `figure.pdf` | vector export, TrueType subset embedded, text still text |
| `figure.png` | raster preview at the declared dpi |
| `figure.ir.json` | the scene IR, so the figure can be rebuilt or edited |
| `result.json` | status, checks, sources, uncertainty, change log |

`result.json` echoes **every field of the case's `output_contract`** with a
`produced` flag, so a missing artefact is visible rather than absent.

## Figure discipline for this work order

            ### Apparatus / route grammar

    * **Stages are columns, and their order is the protocol order.** Use
      `layout.stages`; stage names become `panel-label` texts above the column so
      a reader can follow "sample prep -> acquisition -> analysis" without reading
      the caption.
    * **Apparatus blocks use `hexagon` or `rect`, readouts use `pill`.** Material
      flow between blocks is `kind:"flow"`; a data hand-off between stages is
      `kind:"sequence"`; a parameter that modulates a block is `kind:"signal"`.
    * **Decision points are diamonds with two labelled exits.** Label the edges
      with the condition ("pass QC" / "fail QC"), because an unlabelled branch in
      a methods figure is unusable.
    * **Numbers carry units.** Temperature, volume, time and speed are quoted
      exactly as the protocol states them, with the unit in the label. If the
      protocol omits a value, omit it — do not fill a plausible one.
    * **The route figure is not a Gantt chart.** Duration is only encoded if the
      case supplies durations; otherwise no proportional lengths.


## Failure handling

| Situation | Behaviour |
|---|---|
| `case.json` missing | contract is derived from `task.md`; `contract_source` says so |
| a material is unreadable | listed in `gaps`; no stand-in content is invented |
| a quote is not found verbatim | locator stored with `verified:false`, element listed in `uncertainty` |
| no matplotlib in the runtime | SVG only and the reason recorded in `gaps` |
| text cannot fit | font stepped down, then truncated with an ellipsis, and reported |
| the run dies mid-way | whatever was written stays; `result.json` is written before exit |

## Limits, stated plainly

* Relation extraction is a deterministic verb lexicon, not a parser. It reports
  what it could not resolve instead of guessing; a mis-parse is always visible in
  `probe.md` before it reaches the artefact.
* Routing is orthogonal with a single channel per edge. Very dense graphs (more than ~30 relations) will still cross; split into panels instead.
* This skill performs no statistical testing and fabricates no data, no benchmark
  score and no software state.

## Self-check before you submit

1. `errors == 0` in the build summary.
2. Every drawn element has a `prov` id, or is listed in `uncertainty`.
3. `result.json.status` is `success`, or `partial` with a `gaps` entry that explains
   exactly what is missing.
4. The PDF/PNG you opened matches what `result.json`
   claims — resolution, size, fonts.
5. No file in the output directory is a leftover from an earlier run.

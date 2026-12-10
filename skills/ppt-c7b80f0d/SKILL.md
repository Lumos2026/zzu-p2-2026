---
name: paper-to-academic-deck
description: >
  Convert a paper or long research document into an editable academic deck: one claim per page, each page carrying a figure reference and a locator back to the paper, with speaker notes that say what to say. Use when the case asks for a talk, a journal club deck or a defence deck from a paper.
  Authoring target: 论文转学术 PPT (paper_to_deck). Runs offline and
  deterministically; figures are compiled from a JSON scene IR, slides from a JSON
  plan, and every element keeps a locator back to the source material.
license: MIT
---

# 论文转学术 PPT

## What this skill is for

The case hands you material (a paper, a table, a protocol, a template) and asks for
a deck that a reviewer can trust. The failure this skill
exists to prevent is the confident-looking output nobody can check:

* an entity, a number or a unit that is not in the source;
* a legend that disagrees with what was drawn;
* a page whose claim has no page in the paper behind it;
* an editable file that turns out not to be editable, or overflows when the template is re-applied.

Everything below is built around one rule: **the artefact and its evidence are
produced together, by the same run.**

## When to use it

Use it when the working directory contains a case input (`case.json`, `task.md`,
material files) and the work order names `paper_to_deck` or asks for
a slide deck, talk outline or template-adapted presentation.

Do not use it for: producing animated transitions, or designing a brand identity.

## Runtime contract (what the evaluator gives you)

| Path | Meaning |
|---|---|
| `/input/case.json` | the original case: `case_id`, `materials`, `output_contract` |
| `/input/task.md` | the task statement |
| `/input/<materials>` | the real files — read these, never the labels |
| `/app/work` | scratch space, yours |
| `/app/output` | final artefacts **and** `result.json` |
| `/skills/paper-to-academic-deck` | this skill, installed by the harness |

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
slide outline, the entity and relation
candidates with the sentence behind each, and anything that could not be resolved.
If a material is listed as unreadable, say so — do not substitute a plausible one.

### 2. Write the plan

Author `/app/work/plan.json` by hand, from what
`probe.md` shows. Keep the plan small and explicit —
it is also the artefact that makes your reasoning auditable.

```json
                {
          "title": "How SOCS3 terminates IL-6 signalling",
          "basename": "deck",
          "constraints": {
            "slide_count": 8,
            "minutes": 10
          },
          "slides": [
            {
              "id": "s1",
              "layout": "cover",
              "title": "How SOCS3 terminates IL-6 signalling",
              "claim": "A negative feedback loop, not a passive decay",
              "evidence": [
                "p1"
              ],
              "notes": "Open with the puzzle: IL-6 signalling shuts off in minutes."
            },
            {
              "id": "s2",
              "layout": "content",
              "title": "IL-6 activates STAT3 through a closed loop",
              "claim": "The loop is closed by SOCS3",
              "body": [
                "LPS activates TLR4",
                "NF-kB induces IL-6",
                "IL-6 activates STAT3",
                "SOCS3 inhibits STAT3"
              ],
              "figure": "figure.png",
              "evidence": [
                "p2",
                "p3",
                "p5"
              ],
              "notes": "Walk left to right; the red edge is inhibition."
            }
          ]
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
python scripts/run.py deck --input /input --plan <WORK>/plan.json \
    --out /app/output --work /app/work
```

The build lints, auto-repairs what is deterministic, renders, and writes
`result.json`. Read the printed summary: `errors` must be 0 before you continue.

### 4. Fix what the linter found, then rebuild

Each finding has a `fix` field. The common ones and their real cause:

| Code | Meaning | What to do |
|---|---|---|
| `E001` | text overflows its placeholder | shorten the bullet, or split the page |
| `E003` | page has no evidence locator | bind it to a paper figure/table/sentence |
| `E002` | page has no title | every page asserts something |
| `E004` | no speaker notes | notes carry the narration and the locators |
| `E006` | too many slides for the slot | merge pages |

### 5. Look at the render, then finish

Open the PDF preview (`deck.pdf`) and every `deck-p*.png`. Check: does any title wrap into the body, does a bullet sit on two lines where one was meant, is the figure cropped?

```bash
python scripts/run.py verify --out /app/output
```

`verify` re-reads `result.json` and confirms every declared artefact exists. It
exits non-zero if one does not.

## Output contract

| File | Role |
|---|---|
| `deck.pptx` | editable deck, built through the template's layouts |
| `evidence_map.json` / `outline.md` | the review pack: every claim with its locator |
| `deck.pdf` | rendered preview (office-renderer) |
| `evidence_map.json` | per-slide claim -> locator |
| `outline.md` | speaker-ready outline of the same plan |
| `result.json` | status, checks, sources, uncertainty, change log |

`result.json` echoes **every field of the case's `output_contract`** with a
`produced` flag, so a missing artefact is visible rather than absent.

## Deck discipline for this work order

            ### Paper -> deck grammar

    * **A page is a claim, not a section of the paper.** Titles are sentences that
      assert something ("SOCS3 closes the loop", not "Results"). Each plan entry
      carries `claim` and the body supports it in at most four lines.
    * **Evidence is page-level.** `evidence` lists locator ids; they are written
      into the speaker notes and into `evidence_map.json`. A page with no locator
      is reported as an error by the deck linter — deliberately, because that page
      is the one a reviewer will challenge.
    * **Notes say what to say, not what is written.** One or two sentences of
      narration; the slide already shows the bullets.
    * **Figures are placed, not stretched.** Give the plan a `figure` path from
      `--figures`; the builder fits it inside the content placeholder preserving
      aspect ratio and shrinks the text column beside it.
    * **Structure follows the talk, not the manuscript.** Typical: motivation
      (1) -> question (1) -> method (1-2) -> result (2-3) -> caveat (1) -> takeaway
      (1). The paper's own section count is not the target slide count.


## Failure handling

| Situation | Behaviour |
|---|---|
| `case.json` missing | contract is derived from `task.md`; `contract_source` says so |
| a material is unreadable | listed in `gaps`; no stand-in content is invented |
| a quote is not found verbatim | locator stored with `verified:false`, element listed in `uncertainty` |
| no office renderer in the runtime | PPTX only, `deck.pdf` omitted and the reason recorded in `gaps` |
| text cannot fit | font stepped down, then truncated with an ellipsis, and reported |
| the run dies mid-way | whatever was written stays; `result.json` is written before exit |

## Limits, stated plainly

* Relation extraction is a deterministic verb lexicon, not a parser. It reports
  what it could not resolve instead of guessing; a mis-parse is always visible in
  `probe.md` before it reaches the artefact.
* The deck builder fills layouts it can identify by name or placeholder composition. An unusual master may fall back to the closest layout; that is recorded per slide.
* This skill performs no statistical testing and fabricates no data, no benchmark
  score and no software state.

## Self-check before you submit

1. `errors == 0` in the build summary.
2. Every page has a locator, and `evidence_map.json` has no `missing_evidence`.
3. `result.json.status` is `success`, or `partial` with a `gaps` entry that explains
   exactly what is missing.
4. The PDF you opened matches what `result.json`
   claims — resolution, size, fonts.
5. No file in the output directory is a leftover from an earlier run.

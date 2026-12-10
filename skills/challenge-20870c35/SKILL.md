---
name: academic-talk-structure
description: >
  Organise research material into a page-by-page talk plan with claims, evidence and timing: what goes on each page, in what order, and why. Use when the case asks for the structure, storyline or content plan of an academic presentation, with or without the final slides.
  Authoring target: 学术汇报内容组织 (talk_content_organisation). Runs offline and
  deterministically; figures are compiled from a JSON scene IR, slides from a JSON
  plan, and every element keeps a locator back to the source material.
license: MIT
---

# 学术汇报内容组织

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
material files) and the work order names `talk_content_organisation` or asks for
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
| `/skills/academic-talk-structure` | this skill, installed by the harness |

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
          "title": "10-minute journal club plan",
          "basename": "deck",
          "constraints": {
            "slide_count": 10,
            "minutes": 10
          },
          "slides": [
            {
              "id": "s1",
              "layout": "cover",
              "title": "One paper, one claim",
              "claim": "State the headline before the method",
              "evidence": [
                "p1"
              ],
              "notes": "30 seconds."
            },
            {
              "id": "s2",
              "layout": "content",
              "title": "The open question",
              "claim": "What was unknown before this paper",
              "body": [
                "Context",
                "Gap",
                "Why it matters"
              ],
              "evidence": [
                "p2"
              ],
              "notes": "One minute; no data yet."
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

            ### Content-organisation grammar

    * **The deliverable is a plan, and the plan is checkable.** Each entry answers
      three questions: what does this page claim, which locator backs it, and what
      does the speaker say. `evidence_map.json` is the machine-readable form and
      `outline.md` the human one.
    * **Budget the talk before the pages.** With N minutes and one page per minute
      you have N pages; a plan with 20 pages for a 10-minute slot is a bug, and
      `constraints.slide_count` makes the linter enforce it.
    * **Order by argument, not by chronology.** The methods page goes where the
      audience needs it (usually after the question, before the first result),
      not where it sat in the paper.
    * **Every claim needs a home.** If a locator cannot be found for a claim, it
      does not belong on a page — it belongs in `gaps`.
    * **Say what you will not cover.** A plan that names its own omissions is more
      credible than one that overflows.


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

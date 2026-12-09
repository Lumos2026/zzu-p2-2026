# 学术 PPT 模板与格式适配 — operator manual

`SKILL.md` is what the agent reads. This file is for a human who has to run or
audit the same thing.

## Dependencies

| Need | Version | Why |
|---|---|---|
| Python | 3.9+ | stdlib only for the SVG path |
| matplotlib | 3.x (**optional**) | PDF/PNG export; without it the run degrades to SVG and says so |
| python-pptx | 1.0+ (**required**) | deck construction |
| PIL/Pillow | optional | image aspect fitting in the deck |
| office-renderer (LibreOffice) | any | PPTX -> PDF preview |
| Fonts | any sans + a CJK family | CJK labels fall back through `Noto Sans CJK` -> `Source Han` -> `SimHei` |

Nothing else is installed at runtime; there is no network access in the pipeline.

## The five commands

```bash
python scripts/run.py probe  --input /input --out /app/work
python scripts/run.py deck --input /input --plan /app/work/plan.json \
                        --out /app/output --work /app/work
python scripts/run.py verify --out /app/output
python scripts/run.py selftest --out /tmp/selftest     # engine smoke test
```

`probe --help`, `build --help` and `deck --help` print the flags.

## What each stage writes

| Stage | Writes | You should read |
|---|---|---|
| `probe` | `probe.json`, `probe.md` | `probe.md` — the whole case on one page |
| `build` | `deck.pptx`, `deck.pdf`, `evidence_map.json`, `outline.md`, `result.json` | the printed `errors`/`warnings` counts |
| `verify` | updates `result.json.verify` | its `issues` list |

## How to read `result.json`

* `status`: `success` (no error findings, all artefacts present), `partial`
  (something is missing or an error finding remains), `blocked` (nothing produced).
* `checks.findings[]`: `code`, `severity`, `where`, `message`, `fix`. Errors block a
  `success` status by construction.
* `sources.locators[]`: every quote/cell cited, with `verified`. An unverified
  locator means the quote was not found verbatim in the source — the element is
  still drawn but flagged in `uncertainty`.
* `output_contract`: each file the case asked for, with `produced`.

## Failure modes seen in practice

| Symptom | Cause | Fix |
|---|---|---|
| `blocked`, no materials read | `/input` has no `case.json` and no readable file | check the mount; the probe output names what it tried |
| every locator `verified:false` | the source is a scan with no text layer | use the provided `ocr-tool`, then re-probe |
| `deck.pdf` absent | no LibreOffice in the image | keep the PPTX; the gap is recorded, not hidden |
| CJK shows as boxes | no CJK font in the runtime | export latin-only labels, or install `fonts-noto-cjk` |
| legend on top of a panel | panels added after the legend | call `layout.place_legend` last, or let the builder do it |

## Self-check (run this before submitting)

```bash
python scripts/run.py selftest --out /tmp/selftest && \
python scripts/run.py deck --input /input \
    --plan examples/plan.template.example.json --out /tmp/smoke \
    --work /tmp/smoke-work && \
python -c "import json;d=json.load(open('/tmp/smoke/result.json'));\
print(d['status'], d['checks']['by_severity'])"
```

`selftest` exercises every shape and relation kind; `smoke` proves the example in
this package still builds. Both are offline.

## Layout of this package

```
SKILL.md                 trigger + procedure (agent-facing)
README.md                this file
GITHUB_URL.txt           public repo url + path of this skill
scripts/run.py           entry point
scripts/p2core/          the engine (identical across the nine skills)
references/              task-specific grammar and check list
examples/                one case and one plan, marked as examples
```

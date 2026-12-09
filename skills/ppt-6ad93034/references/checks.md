# Check list

## Scene checks (`checks.lint_scene`)

| Code | Severity | Condition | Typical fix |
|---|---|---|---|
| C001 | error | element outside the canvas | grow the canvas (`layout.fit_canvas`) |
| C002 | error | two nodes overlap | use `layout.column_layout` / `grid` |
| C003 | error | label taller than its node | widen the node or shorten the label |
| C004 | error | edge endpoint does not exist | fix the id |
| C005 | info | directed relations form a cycle | confirm the feedback loop is real |
| C006 | error | duplicate element id | ids must be unique (provenance joins on them) |
| C007 | warn | shape with no label | label it or set `role:"group"` |
| C008 | error | legend disagrees with drawn relations | regenerate the legend |
| C009 | warn | two relation lines cross | reorder nodes, or add a waypoint |
| C010 | warn | CJK text, no CJK font | install a CJK family or use latin labels |
| C011 | info | relation without provenance | cite the sentence |
| C012 | warn | font below 6 pt | enlarge the node |
| C013 | warn | stroke below 0.2 mm | print floor |
| C014 | error | legend on top of content | let `place_legend` choose |

## Chart checks (`checks.lint_chart`)

| Code | Meaning |
|---|---|
| D001 | series length != category count |
| D002 | error-bar count != value count |
| D003 | no y-axis title (therefore no unit) |
| D004 | no x-axis title |
| D005 | series not bound to a source column |
| D006 | series without provenance |
| D007/D008 | heatmap missing or ragged |
| D009 | single series with a legend |

## Deck checks (`checks.lint_deck`, `deck.audit_pptx`)

| Code | Meaning |
|---|---|
| E001 | text overflows its shape (measured on the saved file too) |
| E002 | page without a title |
| E003 | page without an evidence locator |
| E004 | page without speaker notes |
| E005 | notes without a locator |
| E006 | more slides than the fixed count |
| E007 | text shape past the slide edge |
| E008 | image past the slide edge |

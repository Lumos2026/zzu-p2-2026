# Template fit

| Situation | Behaviour |
|---|---|
| template has a layout named like "Title and Content" | used directly |
| naming is localised ("标题和内容") | matched by the same hint list |
| naming is arbitrary | matched by placeholder composition (title + body) |
| nothing matches | closest layout, recorded per slide in `result.json` |
| plan entry has `use_existing: n` | slide n is rewritten in place instead of adding one |

What the builder never does: change the master, set a font family the theme owns,
or delete the template's cover to "clean up".

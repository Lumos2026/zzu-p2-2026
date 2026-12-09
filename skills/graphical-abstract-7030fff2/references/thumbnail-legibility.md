# Thumbnail legibility

| Canvas | At 40 mm wide | Text floor |
|---|---|---|
| 120 x 60 mm | 0.33x | 7 pt (reads at ~2.3 pt on screen — marginal) |
| 90 x 45 mm | 0.44x | 7 pt |
| 60 x 30 mm | 0.67x | 7 pt |

Practical rule: keep the number of distinct text elements under six, each at 7 pt or
larger, and verify with `checks.lint_scene` (C012 fires below 6 pt, C003 when a
label does not fit its box).

# Route templates

Three route shapes cover most protocol figures. Pick by the question the figure
answers:

| Shape | Stages | Use when |
|---|---|---|
| linear | prep -> treatment -> readout | the paper reports one path |
| branching | prep -> [arm A | arm B] -> readout | conditions differ mid-way |
| loop | prep -> assay -> decision -> back to prep | optimisation rounds |

For branching, keep the arms on the same y and give them equal width; a wider arm
reads as the more important one. For loops, route the return edge below the row so
it does not cross the forward path.

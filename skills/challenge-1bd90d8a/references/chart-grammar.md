# Chart grammar — worked decisions

* **Type.** Categories with one measure -> bar. Categories with two or more
  measures -> grouped bar. Ordered numeric index -> line. Two measures only ->
  scatter. Matrix with both axes categorical -> heatmap.
* **Sorting.** Keep the source order unless the source itself sorts
  (dose, time). A re-sorted bar chart silently changes the story.
* **Zero baseline.** Bars start at zero, always. Lines may not, and if they do not,
  the caption says so.
* **Units.** Y axis = `quantity (unit)` parsed from the header. If the header has no
  unit, the axis has no unit and `gaps` records it.
* **Error bars.** Only from a dispersion column or an explicit `±` cell. The caption
  says which (`SEM`, `SD`, `95% CI`).

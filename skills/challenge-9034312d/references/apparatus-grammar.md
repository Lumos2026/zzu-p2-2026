# Apparatus / technical route — worked decisions

* **Block = apparatus or operation; edge = material or data.** If the edge carries
  a sample, it is `flow`; if it carries a file or a decision, it is `sequence`.
* **Parameters annotate, they do not become nodes.** "300 kV, 4 C, 12 h" go into the
  block's `sublabel`, not into separate boxes — otherwise the diagram becomes a
  parameter table with arrows.
* **Decision diamonds carry labelled exits.** "pass QC" / "fail QC" on the two
  edges; an unlabelled branch cannot be followed.
* **Stage labels sit above the column**, so the reader can navigate without reading
  every block.
* **No invented quantities.** If the protocol says "overnight", the label says
  "overnight", not "16 h".

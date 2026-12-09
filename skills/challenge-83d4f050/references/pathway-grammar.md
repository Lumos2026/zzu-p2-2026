# Pathway grammar — worked decisions

| Source sentence | Wrong drawing | Right drawing |
|---|---|---|
| "SOCS3 inhibits STAT3 activation" | SOCS3 -> STAT3 arrow | `inhibit` edge SOCS3 ⊣ STAT3 |
| "IL-10 does not activate TNF-alpha" | activation arrow with a note | `inhibit` edge (negation flips it) |
| "MYD88 forms a complex with IRAK4" | MYD88 -> IRAK4 activation | `associate` edge, or one group box |
| "IL-6 then activates STAT3" | two independent arrows | `activate` edge labelled with the order, or a `sequence` cue |
| "TNF-alpha activates NF-kB through TNFR1" | TNF -> TNFR1 | TNF -> NF-kB, with TNFR1 as an intermediate box when the receptor matters |

`probe.json` reports the sentence index for every triple, so each of these decisions
is checkable against the text rather than against memory.

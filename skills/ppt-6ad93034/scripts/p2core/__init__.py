"""p2core — provenance-first scientific figure & slide compiler.

Design contract (shared by all nine ZZU-P2 skills):

    case.json  ->  Scene IR (JSON)  ->  {SVG, PDF, PNG, PPTX}  +  result.json

Every visual element carries provenance ids that resolve back to a locator in the
original source material.  Nothing is invented: an element either binds to a source
locator, or it is explicitly marked ``unverified`` and reported in ``result.json``.

Modules
-------
contract   read /input (case.json, task.md, materials) without guessing
sources    source locators and the provenance registry
ir         Scene IR dataclasses + relation semantics (activate / inhibit / ...)
layout     deterministic layout helpers (rows, columns, grids, arrows, text wrap)
svgr       dependency-free SVG renderer (text stays text, layers stay groups)
mplr       matplotlib renderer (PDF/PNG at print resolution, same IR)
charts     tabular data -> chart spec -> IR panel (legend bound to data columns)
deck       PPTX deck builder (template-preserving, notes carry evidence)
checks     scene / chart / deck linters — findings, not opinions
result     result.json assembler (status, sources, uncertainty, change log)
cli        ``python -m p2core run`` entry point
"""

__version__ = "2.0.0"

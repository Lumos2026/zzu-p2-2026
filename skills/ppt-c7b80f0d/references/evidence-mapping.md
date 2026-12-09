# Evidence mapping

`evidence_map.json`:

```json
{"case_id": "...",
 "slides": [{"id": "s2", "title": "...", "claim": "...", "figure": "figure.png",
             "evidence": [{"id": "p3", "doc": "paper.pdf", "page": 3,
                           "quote": "...", "verified": true}],
             "missing_evidence": []}]}
```

* `missing_evidence` lists ids the plan referenced that no locator backs — a
  non-empty list means the page cites something that does not exist.
* The same ids appear in the slide notes as `[p3] paper.pdf p.3 — "quote"`, so a
  reader in presentation mode can trace a claim without opening the JSON.

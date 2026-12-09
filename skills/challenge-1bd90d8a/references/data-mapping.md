# Data mapping record

Every chart emits `chart_mapping` into `result.json`:

```json
{"chart_id": "chart-1", "chart_type": "bar", "source_table": "fig3_data.csv",
 "axis": {"x": "condition", "y": "expression (TPM)", "unit": "TPM"},
 "series": [{"name": "expression (TPM)", "column": "expression (TPM)",
             "n": 4, "errors": true, "prov": ["p1", "p2", "p3"]}]}
```

The `prov` ids resolve in `sources.locators[]` to a table, row and column, so
"which cell is this bar" is answerable without re-reading the data. `verify_chart`
re-reads the table and compares every value; a mismatch lands in
`uncertainty[]` before export.

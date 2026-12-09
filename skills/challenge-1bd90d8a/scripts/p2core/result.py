"""result.json: the honest machine-readable record of what actually happened.

The runtime contract asks for ``result.json`` with **all original output_contract
fields** plus ``case_id``, honest status, sources, uncertainty and change records.  This
module guarantees that:

* every key the case asked for is present in the result, even when the answer is
  "not produced" — with the reason, never silently dropped;
* ``status`` is one of ``success | partial | blocked`` and is derived from the checks and
  gaps rather than asserted;
* ``sources`` lists the locators actually cited, with their verified flag;
* ``change_log`` records every deterministic repair or substitution the Skill made.
"""

from __future__ import annotations

import datetime as _dt
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence

from . import contract
from .checks import summarize as summarize_findings


def now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass
class RunLog:
    """Collects the run narrative that ends up in ``change_log`` / ``decisions``."""
    started: float = field(default_factory=time.time)
    steps: List[Dict[str, Any]] = field(default_factory=list)
    decisions: List[Dict[str, str]] = field(default_factory=list)

    def step(self, name: str, **detail: Any) -> None:
        self.steps.append({"step": name, "at": now(), "elapsed_s": round(time.time() - self.started, 1),
                           **detail})

    def decide(self, what: str, why: str, evidence: str = "") -> None:
        self.decisions.append({"decision": what, "reason": why, "evidence": evidence})

    def elapsed(self) -> float:
        return round(time.time() - self.started, 1)


def file_entry(path: str, role: str = "artifact", **extra: Any) -> Dict[str, Any]:
    entry: Dict[str, Any] = {
        "role": role,
        "path": os.path.basename(path) if path else "",
        "exists": bool(path) and os.path.exists(path),
        "bytes": os.path.getsize(path) if path and os.path.exists(path) else 0,
    }
    entry.update({k: v for k, v in extra.items() if v is not None})
    return entry


def derive_status(errors: int, gaps: Sequence[str], produced: int, expected: int) -> str:
    if produced == 0:
        return "blocked"
    if errors or gaps or produced < expected:
        return "partial"
    return "success"


def assemble(case: "contract.Case", run: RunLog, artifacts: Sequence[Dict[str, Any]],
             checks: Sequence[Dict[str, str]], sources: Any = None,
             gaps: Sequence[str] = (), uncertainty: Sequence[Dict[str, str]] = (),
             extra: Optional[Dict[str, Any]] = None,
             manifest: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Build the result dict.  ``artifacts`` are :func:`file_entry` dicts."""
    check_summary = checks if isinstance(checks, dict) else summarize_findings(checks)
    errors = check_summary.get("by_severity", {}).get("error", 0)
    produced = sum(1 for a in artifacts if a.get("exists"))
    expected = max(len([f for f in case.output_contract.get("files", [])
                        if isinstance(f, dict) and f.get("path")]), 1)
    status = derive_status(errors, gaps, produced, expected)

    src_summary: Dict[str, Any] = {"documents": [], "tables": [], "locators": []}
    if sources is not None:
        for name in getattr(sources, "docs", {}):
            src_summary["documents"].append(name)
        for name, tbl in getattr(sources, "tables", {}).items():
            src_summary["tables"].append({"name": name, "columns": tbl.get("columns", [])[:24],
                                          "rows": tbl.get("n", 0)})
        src_summary["locators"] = getattr(sources, "evidence", lambda: [])()
        src_summary["verify"] = getattr(sources, "verify_all", lambda: {})()
        src_summary["warnings"] = list(getattr(sources, "warnings", []))

    result: Dict[str, Any] = {
        "case_id": case.case_id,
        "status": status,
        "generated_at": now(),
        "skill": {"name": "p2core", "version": "2.0.0",
                  "contract_source": case.contract_source},
        "runtime": {"elapsed_s": run.elapsed(), "case_dir": case.input_dir},
        "outputs": list(artifacts),
        "checks": check_summary,
        "sources": src_summary,
        "gaps": list(gaps),
        "uncertainty": list(uncertainty),
        "change_log": run.steps,
        "decisions": run.decisions,
        "contract": {
            "declared_files": case.output_contract.get("files", []),
            "presets": case.output_contract.get("presets", []),
            "defaulted_fields": case.output_contract.get("_defaulted_fields", []),
            "source": case.contract_source,
        },
        "warnings": list(case.warnings),
    }
    if extra:
        result.update(extra)
    if manifest:
        result["manifest"] = manifest

    # echo every original output_contract field, resolved or explicitly unmet
    by_path = {os.path.basename(a.get("path", "")): a for a in artifacts}
    contract_echo: Dict[str, Any] = {}
    for key, val in case.output_contract.items():
        if key.startswith("_") or key in ("files", "presets"):
            continue
        contract_echo[key] = val
    for f in case.output_contract.get("files", []):
        if not isinstance(f, dict) or not f.get("path"):
            continue
        name = os.path.basename(str(f["path"]))
        art = by_path.get(name)
        if art is None and name == os.path.basename(
                str(case.output_contract.get("result_json") or "result.json")):
            art = {"exists": True, "bytes": 0, "path": name}
        contract_echo[str(f["path"])] = {
            "role": f.get("role", "artifact"),
            "produced": bool(art and art.get("exists")),
            "bytes": art.get("bytes", 0) if art else 0,
        }
    result["output_contract"] = contract_echo
    return result


def write(out_dir: str, result: Dict[str, Any], name: str = "result.json") -> str:
    path = os.path.join(out_dir, name)
    contract.write_json(path, result)
    return path


def declare_gaps(*items: Optional[str]) -> List[str]:
    return [i for i in items if i]

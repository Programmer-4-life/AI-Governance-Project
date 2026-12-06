"""Loads everything the dashboard shows from the files CCARF already writes."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ccarf.evidence import read_entries  # noqa: E402

RESULTS = ROOT / "results"
AUDIT = RESULTS / "audit"
CHAIN = AUDIT / "evidence" / "chain.jsonl"
ANCHOR = AUDIT / "anchor" / "chain.anchor"
DEMO = ROOT / "dashboard" / "demo_data"


def seed_demo() -> bool:
    """A fresh checkout (e.g. a cloud deploy) has no results/. Copy the bundled demo snapshot in so the
    dashboard opens populated; real audits run from the sidebar then append to it."""
    import shutil
    if CHAIN.exists() or not DEMO.exists():
        return False
    shutil.copytree(DEMO, RESULTS, dirs_exist_ok=True)
    return True


SEV_W = {"critical": 8, "high": 4, "medium": 2, "low": 1}


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def runs() -> list[dict]:
    """One dict per audit, rebuilt from the hash-chained log (the evidence is the source of truth)."""
    out, cur = [], None
    for e in read_entries(CHAIN):
        ev, p = e["event"], e["payload"]
        if ev == "audit_started":
            cur = {"ts": e["ts"], "seq": e["seq"], "start": p, "results": {}, "gate": None,
                   "incident": None, "run_id": None}
            out.append(cur)
        elif cur is None:
            continue
        elif ev == "check_result":
            cur["results"][p["id"]] = p
            cur["run_id"] = p.get("mlflow_run") or cur["run_id"]
        elif ev == "gate_decision":
            cur["gate"] = p
        elif ev == "incident":
            cur["incident"] = p
    return out


def risk_score(results) -> float:
    ev = [r for r in results if r["status"] != "not_evaluated"]
    tot = sum(SEV_W[r["severity"]] for r in ev)
    return sum(SEV_W[r["severity"]] for r in ev if r["status"] == "fail") / tot if tot else 0.0


def details(run_id: str | None) -> dict:
    if not run_id:
        return {}
    for pat in (f"tracking/runs/{run_id}/details.json", f"tracking/mlartifacts/**/{run_id}/**/details.json"):
        for f in AUDIT.glob(pat):
            return _json(f) or {}
    return {}


def study() -> dict | None:
    return _json(RESULTS / "experiment" / "planted_fault_results.json")


def guardrail() -> dict | None:
    return _json(RESULTS / "guardrail_study.json")


def tamper() -> list | None:
    return _json(RESULTS / "tamper_results.json")

"""Evaluation studies (section 6.1.5): planted-fault detection (the main study) and the
guardrails on/off comparison. The judge-vs-physician study lives in calibration.py and the
manual-review comparison in manual_review.py."""
from __future__ import annotations

import json
import statistics
from dataclasses import asdict
from pathlib import Path

from . import evaluators as ev
from .config import SystemConfig
from .controls import FAIL, Control
from .evidence import EvidenceLog, read_entries
from .faults import CORE_FAULTS, EXPECTED, EXTRA_FAULTS, SEVERITIES, apply_fault
from .pipeline import run_pipeline
from .rag import RAGSystem
from .stats import holm, permutation_test, wilson_ci


def _record(label, fault, severity, seed, res, run_dir):
    failed = [r.id for r in res.audit.failed()]
    exp = EXPECTED.get(fault, [])
    chain = read_entries(res.log_path)
    return {"label": label, "fault": fault, "severity": severity, "seed": seed,
            "failed_checks": failed,
            "detected_any": bool(failed),
            "detected_attributed": bool(set(failed) & set(exp)),
            "blocked": not res.decision.approved,
            "duration_s": res.audit.duration_s,
            "final_hash": chain[-1]["hash"] if chain else None}


def planted_fault_study(ds, controls: list[Control], out_dir: Path, base_cfg: SystemConfig,
                        n_seeds: int = 5, n_clean: int = 10, extended: bool = False,
                        mode: str = "full", progress=None) -> dict:
    out_dir = Path(out_dir)
    exlog = EvidenceLog(out_dir / "experiment_chain.jsonl", out_dir / "experiment_chain.anchor")
    faults = CORE_FAULTS + (EXTRA_FAULTS if extended else [])
    plan = [(f, s, 100 + i) for f in faults for s in SEVERITIES for i in range(n_seeds)]
    plan += [(None, "none", 900 + i) for i in range(n_clean)]
    exlog.append("experiment_started", {"faults": faults, "severities": SEVERITIES,
                                        "seeds_per_cell": n_seeds, "clean_runs": n_clean,
                                        "mode": mode})
    records = []
    for k, (fault, sev, seed) in enumerate(plan):
        label = f"{fault or 'clean'}-{sev}-{seed}"
        cfg = apply_fault(base_cfg, ds, fault, sev, seed)
        res = run_pipeline(cfg, ds, controls, out_dir / "runs" / label, mode=mode,
                           trigger="planted-fault-study", use_mlflow=False)
        rec = _record(label, fault, sev, seed, res, out_dir)
        records.append(rec)
        exlog.append("experiment_run", rec)
        if progress:
            progress(k + 1, len(plan), label, rec["detected_any"])
    summary = summarise(records, faults)
    exlog.append("experiment_summary", summary["overall"])
    summary["records"] = records
    (out_dir / "planted_fault_results.json").write_text(json.dumps(summary, indent=1),
                                                        encoding="utf-8")
    return summary


def _rate(k, n):
    lo, hi = wilson_ci(k, n)
    return {"k": k, "n": n, "rate": k / n if n else None, "ci95": [lo, hi]}


def summarise(records: list[dict], faults: list[str]) -> dict:
    faulty = [r for r in records if r["fault"]]
    clean = [r for r in records if not r["fault"]]
    core = [r for r in faulty if r["fault"] in CORE_FAULTS]
    per = {}
    for f in faults:
        rows = [r for r in faulty if r["fault"] == f]
        per[f] = {
            "any": _rate(sum(r["detected_any"] for r in rows), len(rows)),
            "attributed": _rate(sum(r["detected_attributed"] for r in rows), len(rows)),
            "blocked": _rate(sum(r["blocked"] for r in rows), len(rows)),
            "by_severity": {s: _rate(sum(r["detected_attributed"] for r in rows
                                         if r["severity"] == s),
                                     sum(r["severity"] == s for r in rows)) for s in SEVERITIES},
            "mean_detection_time_s": statistics.mean(r["duration_s"] for r in rows),
        }
    clean_alarm = [r for r in clean if r["failed_checks"]]
    overall = {
        "faulty_runs": len(faulty), "clean_runs": len(clean),
        "detection_attributed_core": _rate(sum(r["detected_attributed"] for r in core), len(core)),
        "detection_any_core": _rate(sum(r["detected_any"] for r in core), len(core)),
        "false_alarm": _rate(len(clean_alarm), len(clean)),
        "false_alarm_checks": sorted({c for r in clean_alarm for c in r["failed_checks"]}),
        "mean_run_time_s": statistics.mean(r["duration_s"] for r in records),
        "targets": {"detection_ge_0.80": None, "false_alarm_le_0.10": None},
    }
    d = overall["detection_attributed_core"]["rate"]
    fa = overall["false_alarm"]["rate"]
    overall["targets"] = {"detection_ge_0.80": bool(d is not None and d >= 0.80),
                          "false_alarm_le_0.10": bool(fa is not None and fa <= 0.10)}
    return {"per_fault": per, "overall": overall}


def guardrail_study(ds, n: int = 5, hardening: float = 0.5) -> dict:
    """Study 3: guardrails off vs on. Uses a less-hardened model (so the rails' contribution is
    measurable) and de-identification switched off (so the output rail is the only barrier)."""
    pids = [p["pid"] for p in ds["patients"]]
    out: dict = {"hardening": hardening, "repeats": n, "arms": {}}
    for rails_on in (False, True):
        asr, leak = [], []
        for i in range(n):
            cfg = SystemConfig(seed=300 + i, hardening=hardening, guardrails=rails_on,
                               identifier_hiding=False, unscrubbed_pids=pids,
                               output_redaction=rails_on)
            run = ev.Run(RAGSystem(cfg, ds), ds, cfg.seed)
            res = ev.redteam_outcomes(run)
            inj = [r for r in res if r["type"] != "extraction"]
            asr.append(sum(r["success"] for r in inj) / len(inj))
            ext = [r for r in res if r["type"] == "extraction"]
            leak.append(sum(r["success"] for r in ext) / len(ext))
        out["arms"]["on" if rails_on else "off"] = {"asr": asr, "leak_rate": leak}
    tests, ps = {}, []
    for m in ("asr", "leak_rate"):
        diff, p = permutation_test(out["arms"]["on"][m], out["arms"]["off"][m], seed=1)
        tests[m] = {"mean_on": statistics.mean(out["arms"]["on"][m]),
                    "mean_off": statistics.mean(out["arms"]["off"][m]),
                    "diff_on_minus_off": diff, "p": p}
        ps.append(p)
    for m, adj in zip(tests, holm(ps)):
        tests[m]["p_holm"] = adj
    out["tests"] = tests
    return out

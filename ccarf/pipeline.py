"""Evidence layer orchestration: audit -> track in MLflow -> hash-chained log -> gate."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from . import gate as gate_mod
from .audit import AuditResult, CheckResult, run_audit, score
from .config import SystemConfig
from .controls import Control, select
from .evidence import EvidenceLog
from .tracking import Tracker


@dataclass
class PipelineResult:
    audit: AuditResult
    decision: gate_mod.GateDecision
    run_id: str
    log_path: Path


def run_pipeline(cfg: SystemConfig, ds: dict, controls: list[Control], out_dir: Path,
                 mode: str = "full", trigger: str = "manual", with_ci: bool = False,
                 use_mlflow: bool | None = None, ref_scores=None, labels_path=None,
                 guardrail_tuner: str | None = None, approver: str | None = None,
                 system=None) -> PipelineResult:
    from .governance import check_separation

    out_dir = Path(out_dir)
    log = EvidenceLog(out_dir / "evidence" / "chain.jsonl",
                      out_dir / "anchor" / "chain.anchor")
    tracker = Tracker(out_dir / "tracking", use_mlflow=use_mlflow)
    sel = select(controls, mode)

    log.append("audit_started", {"trigger": trigger, "mode": mode,
                                 "system_fingerprint": cfg.fingerprint(),
                                 "config": cfg.to_dict() | {"extra_docs": len(cfg.extra_docs)},
                                 "checks": [c.id for c in sel]})
    audit = run_audit(cfg, ds, controls, mode, with_ci, ref_scores, labels_path, system)

    run_id = tracker.log_run(
        f"audit-{cfg.fingerprint()}-{mode}",
        {"fingerprint": cfg.fingerprint(), "mode": mode, "trigger": trigger,
         "seed": cfg.seed, "tracking_backend": tracker.backend},
        {r.id: r.value for r in audit.results if r.value is not None},
        {"check_results.json": [asdict(r) for r in audit.results],
         "details.json": audit.details})

    logged = 0
    for r in audit.results:
        log.append("check_result", asdict(r) | {"mlflow_run": run_id})
        logged += 1

    # evidence-layer checks are computed from the chain itself
    ver = log.verify()
    in_chain = sum(1 for e in log.entries()
                   if e["event"] == "check_result" and e["payload"].get("mlflow_run") == run_id)
    ev_metrics = {"log_integrity": 1.0 if ver.ok else 0.0,
                  "evidence_completeness": in_chain / max(1, len(audit.results))
                  if run_id else 0.0}
    ev_results = score([c for c in sel if c.layer == "evidence"], ev_metrics)
    for r in ev_results:
        log.append("check_result", asdict(r) | {"mlflow_run": run_id})
    audit.results += ev_results
    audit.metrics.update(ev_metrics)

    approved_file = out_dir / "approved_version.json"
    decision = gate_mod.decide(audit.results, approved_file)
    if not check_separation(guardrail_tuner, approver):
        decision.approved = False
        decision.blocking.append("SEPARATION-OF-DUTIES")
    log.append("gate_decision", {"verdict": decision.verdict, "blocking": decision.blocking,
                                 "warnings": decision.warnings,
                                 "not_evaluated": decision.not_evaluated,
                                 "rollback_to": decision.rollback_to,
                                 "approver": approver, "guardrail_tuner": guardrail_tuner})
    if not decision.approved:
        log.append("incident", {"severity": "critical", "failed_checks": decision.blocking,
                                "system_fingerprint": cfg.fingerprint(),
                                "action": f"release blocked; roll back to {decision.rollback_to}",
                                "notify": "named responsible person"})
    else:
        gate_mod.record_approval(approved_file, cfg.fingerprint(), run_id)
    return PipelineResult(audit, decision, run_id, log.path)

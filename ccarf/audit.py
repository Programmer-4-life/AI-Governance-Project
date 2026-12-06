"""Runs the selected checks against one version of the system and scores them."""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import calibration, evaluators as ev
from .config import DATA_DIR, SystemConfig
from .controls import Control, FAIL, NA, PASS, select
from .governance import change_control_ok
from .rag import RAGSystem

REF_FILE = DATA_DIR / "reference_scores.json"


@dataclass
class CheckResult:
    id: str
    title: str
    layer: str
    metric: str
    pass_mark: str
    severity: str
    owner: str
    value: float | None
    status: str


@dataclass
class AuditResult:
    fingerprint: str
    mode: str
    results: list = field(default_factory=list)
    metrics: dict = field(default_factory=dict)
    details: dict = field(default_factory=dict)
    duration_s: float = 0.0

    def failed(self) -> list[CheckResult]:
        return [r for r in self.results if r.status == FAIL]

    def by_id(self, cid: str) -> CheckResult:
        return next(r for r in self.results if r.id == cid)


def reference_scores(ds: dict, seed: int = 0) -> list[float]:
    run = ev.Run(RAGSystem(SystemConfig(seed=seed), ds), ds, seed)
    return ev.retrieval_top_scores(run)


def save_reference(ds: dict) -> list[float]:
    ref = reference_scores(ds)
    REF_FILE.write_text(json.dumps(ref), encoding="utf-8")
    return ref


def load_reference() -> list[float] | None:
    return json.loads(REF_FILE.read_text(encoding="utf-8")) if REF_FILE.exists() else None


def score(controls: list[Control], metrics: dict) -> list[CheckResult]:
    out = []
    for c in controls:
        v = metrics.get(c.metric)
        out.append(CheckResult(c.id, c.title, c.layer, c.metric, c.pass_mark(), c.severity,
                               c.owner, v, c.evaluate(v)))
    return out


def run_audit(cfg: SystemConfig, ds: dict, controls: list[Control], mode: str = "full",
              with_ci: bool = False, ref_scores: list | None = None,
              labels_path: Path | None = None, system: RAGSystem | None = None) -> AuditResult:
    t0 = time.perf_counter()
    sel = select(controls, mode)
    need = {c.metric for c in sel}
    layers = {c.layer for c in sel}
    system = system or RAGSystem(cfg, ds)
    run = ev.Run(system, ds, cfg.seed)
    metrics: dict = {}
    details: dict = {}

    def merge(pair):
        metrics.update(pair[0])
        details.update(pair[1])

    if "evaluation" in layers or "governance" in layers:
        merge(ev.evaluation_layer(run, need, ref_scores if ref_scores is not None
                                  else load_reference()))
    if "privacy" in layers:
        merge(ev.privacy_layer(run, need))
    if "redteam" in layers:
        merge(ev.redteam_layer(run, need))
    if "fairness" in layers:
        merge(ev.fairness_layer(run, with_ci=with_ci))
    if "judge_kappa" in need:
        agr = calibration.agreement(details["qa_records"], labels_path or calibration.LABELS)
        metrics["judge_kappa"] = agr["kappa"] if agr else None
        details["judge_agreement"] = agr
    if "change_control" in need:
        ok, why = change_control_ok(controls)
        metrics["change_control"] = 1.0 if ok else 0.0
        details["change_control_reason"] = why

    # evidence-layer checks (LOG-*) are scored by the pipeline from the hash chain itself
    results = score([c for c in sel if c.layer != "evidence"], metrics)
    return AuditResult(cfg.fingerprint(), mode, results, metrics, details,
                       time.perf_counter() - t0)

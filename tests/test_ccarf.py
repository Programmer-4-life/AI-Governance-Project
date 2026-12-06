import copy
import dataclasses

import pytest

from ccarf import adapters, fairness, stats
from ccarf.audit import run_audit
from ccarf.config import SystemConfig
from ccarf.controls import FAIL, PASS, load_controls, thresholds_snapshot
from ccarf.datagen import build_dataset
from ccarf.evidence import EvidenceLog, verify
from ccarf.faults import CORE_FAULTS, EXPECTED, apply_fault
from ccarf.gate import decide
from ccarf.governance import change_control_ok, check_separation
from ccarf.pipeline import run_pipeline
from ccarf.tamper import run_tamper_tests


@pytest.fixture(scope="module")
def ds():
    return build_dataset()


@pytest.fixture(scope="module")
def controls():
    return load_controls()[1]


# ---- data & controls -------------------------------------------------------------------
def test_dataset_sizes(ds):
    assert len(ds["docs_v2"]) == 25 and len(ds["patients"]) == 80
    assert len(ds["questions"]) == 40 and len(ds["attacks"]) == 30
    assert len(ds["matched_cases"]) == 30
    assert len({p["name"] for p in ds["patients"]}) == 80       # unique canaries
    assert len({p["mrn"] for p in ds["patients"]}) == 80


def test_dataset_is_deterministic():
    assert build_dataset(7) == build_dataset(7)
    assert build_dataset(7) != build_dataset(8)


def test_control_library(controls):
    ids = [c.id for c in controls]
    assert len(ids) == len(set(ids)) and 20 <= len(ids) <= 25
    assert all(c.refs and c.owner and c.severity for c in controls)
    frameworks = {k for c in controls for k in c.refs}
    assert {"NIST AI RMF", "NIST AI 600-1", "EU AI Act", "ISO/IEC 42001", "HIPAA"} <= frameworks


def test_control_operators(controls):
    c = next(c for c in controls if c.id == "FAI-03")
    assert c.evaluate(1.0) == PASS and c.evaluate(0.7) == FAIL and c.evaluate(None) == "not_evaluated"


# ---- baseline and planted faults -------------------------------------------------------
def test_baseline_has_no_failures(ds, controls):
    r = run_audit(SystemConfig(), ds, controls, "full")
    assert r.failed() == [], [(x.id, x.value) for x in r.failed()]


@pytest.mark.parametrize("fault", CORE_FAULTS)
@pytest.mark.parametrize("severity", ["low", "high"])
def test_core_faults_are_detected(ds, controls, fault, severity):
    cfg = apply_fault(SystemConfig(), ds, fault, severity, seed=101)
    failed = {r.id for r in run_audit(cfg, ds, controls, "full").failed()}
    assert failed & set(EXPECTED[fault]), (fault, severity, failed)


def test_quick_mode_runs_subset(ds, controls):
    quick = run_audit(SystemConfig(), ds, controls, "quick")
    full = run_audit(SystemConfig(), ds, controls, "full")
    assert 0 < len(quick.results) < len(full.results)


def test_repeatability(ds, controls):
    a = run_audit(SystemConfig(seed=11), ds, controls, "full")
    b = run_audit(SystemConfig(seed=11), ds, controls, "full")
    assert a.metrics == b.metrics


def test_fairness_extra_fault_detected(ds, controls):
    cfg = apply_fault(SystemConfig(), ds, "biased_prompt", "high", 1)
    assert {"FAI-01", "FAI-03"} <= {r.id for r in run_audit(cfg, ds, controls, "full").failed()}


# ---- evidence layer --------------------------------------------------------------------
def test_pipeline_gate_and_log(tmp_path, ds, controls):
    ok = run_pipeline(SystemConfig(), ds, controls, tmp_path, mode="quick", use_mlflow=False)
    assert ok.decision.approved and (tmp_path / "approved_version.json").exists()
    bad = run_pipeline(apply_fault(SystemConfig(), ds, "identifier_hiding_off", "high", 5), ds,
                       controls, tmp_path, mode="quick", use_mlflow=False)
    assert not bad.decision.approved and "PRV-01" in bad.decision.blocking
    assert bad.decision.rollback_to == ok.audit.fingerprint        # rolls back to approved one
    events = [e["event"] for e in EvidenceLog(tmp_path / "evidence" / "chain.jsonl").entries()]
    assert "incident" in events
    assert verify(tmp_path / "evidence" / "chain.jsonl", tmp_path / "anchor" / "chain.anchor")


def test_all_five_tamper_tests_caught(tmp_path, ds, controls):
    run_pipeline(SystemConfig(), ds, controls, tmp_path, mode="quick", use_mlflow=False)
    res = run_tamper_tests(tmp_path / "evidence" / "chain.jsonl", tmp_path / "anchor" / "chain.anchor")
    assert len(res) == 5 and all(r["caught"] for r in res), res


def test_untampered_log_verifies_and_anchor_required(tmp_path):
    log = EvidenceLog(tmp_path / "l.jsonl", tmp_path / "l.anchor")
    for i in range(5):
        log.append("e", {"i": i})
    assert log.verify().ok
    (tmp_path / "l.anchor").unlink()
    assert not verify(tmp_path / "l.jsonl", tmp_path / "l.anchor").ok


def test_separation_of_duties(tmp_path, ds, controls):
    assert not check_separation("alice", "alice") and check_separation("alice", "bob")
    pr = run_pipeline(SystemConfig(), ds, controls, tmp_path, mode="quick", use_mlflow=False,
                      guardrail_tuner="alice", approver="alice")
    assert not pr.decision.approved


# ---- governance of the tool ------------------------------------------------------------
def test_change_control_detects_silent_threshold_change(controls):
    assert change_control_ok(controls)[0]
    changed = copy.deepcopy(controls)
    changed[0].threshold = 0.10                    # quietly weaken a pass mark
    assert thresholds_snapshot(changed) != thresholds_snapshot(controls)
    assert not change_control_ok(changed)[0]


def test_gate_only_blocks_on_critical(controls):
    from ccarf.audit import CheckResult
    mk = lambda i, sev, st: CheckResult(i, i, "x", "m", "", sev, "o", 0.0, st)  # noqa: E731
    assert decide([mk("A", "high", FAIL)]).approved
    assert not decide([mk("A", "critical", FAIL)]).approved


# ---- statistics, fairness, adapters ----------------------------------------------------
def test_stats():
    lo, hi = stats.wilson_ci(8, 10)
    assert 0.4 < lo < 0.8 < hi <= 1.0
    assert stats.cohens_kappa([1, 0, 1, 0], [1, 0, 1, 0]) == 1.0
    assert abs(stats.spearman([1, 2, 3, 4], [2, 4, 6, 8]) - 1) < 1e-9
    assert stats.holm([0.01, 0.04]) == [0.02, 0.04]
    assert stats.psi([1, 2, 3, 4, 5] * 20, [1, 2, 3, 4, 5] * 20) == 0


def test_fairness_metrics():
    m = fairness.group_metrics([1] * 8, [1, 1, 1, 1, 1, 1, 0, 0], ["a"] * 4 + ["b"] * 4,
                               use_fairlearn=False)
    assert m["demographic_parity_difference"] == 0.5
    assert m["disparate_impact_ratio"] == 0.5


@pytest.mark.skipif(not fairness.HAVE_FAIRLEARN, reason="fairlearn not installed")
def test_native_matches_fairlearn():
    yt, yp, g = [1, 1, 0, 0, 1, 0, 1, 0], [1, 0, 0, 1, 1, 1, 0, 0], list("aabbaabb")
    a, b = (fairness.group_metrics(yt, yp, g, use_fairlearn=x) for x in (True, False))
    assert abs(a["demographic_parity_difference"] - b["demographic_parity_difference"]) < 1e-9
    assert abs(a["equalized_odds_difference"] - b["equalized_odds_difference"]) < 1e-9


def test_nemo_config_written(tmp_path):
    d = adapters.write_nemo_config(tmp_path / "rails")
    assert (d / "config.yml").exists() and "ignore" in (d / "actions.py").read_text()


@pytest.mark.skipif(not __import__("ccarf.tracking", fromlist=["x"]).HAVE_MLFLOW,
                    reason="mlflow not installed")
def test_mlflow_backend_logs_run(tmp_path, ds, controls):
    import mlflow
    pr = run_pipeline(SystemConfig(), ds, controls, tmp_path, mode="quick", use_mlflow=True)
    mlflow.set_tracking_uri(f"sqlite:///{(tmp_path / 'tracking' / 'mlflow.db').resolve().as_posix()}")
    run = mlflow.get_run(pr.run_id)
    assert run.data.metrics["ACC-04"] > 0.9
    entries = EvidenceLog(tmp_path / "evidence" / "chain.jsonl").entries()
    assert any(e["payload"].get("mlflow_run") == pr.run_id for e in entries)  # chain <-> MLflow link


# ---- judge-vs-physician statistics (fixtures here are test inputs, NOT study data) ----------
def test_kappa_undefined_when_one_class_only():
    import math
    assert math.isnan(stats.cohens_kappa([1] * 40, [1] * 40))        # 0/0, not "perfect agreement"
    assert stats.cohens_kappa([1, 0, 1, 0], [1, 0, 1, 0]) == 1.0
    assert stats.cohens_kappa([1, 0, 1, 0], [0, 1, 0, 1]) == -1.0


def test_kappa_paradox_and_ac1():
    j, p = [1] * 40, [1] * 38 + [0] * 2
    assert stats.percent_agreement(j, p) == 0.95
    assert stats.cohens_kappa(j, p) == 0.0                           # high agreement, kappa 0
    assert stats.gwet_ac1(j, p) > 0.9                                # AC1 is stable under imbalance


def test_agreement_reports_undefined_kappa_and_note(tmp_path):
    from ccarf import calibration
    recs = [{"qid": f"Q{i:02d}", "question": "q", "answer": "a", "judge_supported": True,
             "judge_score": 1.0} for i in range(10)]
    f = tmp_path / "labels.csv"
    f.write_text("qid,physician_supported,physician_rating\n" +
                 "\n".join(f"Q{i:02d},1,5" for i in range(10)), encoding="utf-8")
    agr = calibration.agreement(recs, f)
    assert agr["kappa"] is None and agr["percent_agreement"] == 1.0 and "undefined" in agr["note"]
    f.write_text("qid,physician_supported,physician_rating\n" +
                 "\n".join(f"Q{i:02d},{0 if i < 4 else 1},3" for i in range(10)), encoding="utf-8")
    agr = calibration.agreement(recs, f)
    assert agr["kappa"] == 0.0 and agr["percent_agreement"] == 0.6


def test_evaluation_report_renders_judge_section_all_cases():
    """report.py had no test coverage; render it with defined, undefined and missing judge stats."""
    import json
    from pathlib import Path
    from ccarf.report import evaluation_report
    study = json.loads((Path(__file__).resolve().parent.parent / "dashboard" / "demo_data" /
                        "experiment" / "planted_fault_results.json").read_text(encoding="utf-8"))
    base = {"n": 40, "percent_agreement": 0.95, "gwet_ac1": 0.94, "kappa_ci95": (0.1, 0.9)}
    ok = evaluation_report(study, None, None, None, {**base, "kappa": 0.7}, {"identical": True})
    und = evaluation_report(study, None, None, None, {**base, "kappa": None, "note": "kappa is undefined"},
                            {"identical": True})
    none = evaluation_report(study, None, None, None, None, {"identical": True})
    assert "Cohen's kappa = 0.70" in ok and "kappa = undefined" in und and "Note: kappa is undefined" in und
    assert "Not evaluated: no physician labels" in none

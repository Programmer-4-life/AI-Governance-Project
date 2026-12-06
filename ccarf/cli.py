"""One command line for the whole framework:  python -m ccarf <command>"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import adapters, calibration, manual_review
from .audit import load_reference, run_audit, save_reference
from .config import DATA_DIR, DEFAULT_SEED, RESULTS_DIR, SystemConfig
from .controls import load_controls, traceability_markdown
from .datagen import build_dataset, load_dataset, write_dataset
from .evidence import EvidenceLog, verify
from .experiment import guardrail_study, planted_fault_study
from .faults import CORE_FAULTS, EXTRA_FAULTS, apply_fault
from .governance import approve_snapshot
from .pipeline import run_pipeline
from .report import audit_report, evaluation_report
from .tamper import run_tamper_tests

AUDIT_DIR = RESULTS_DIR / "audit"


def _w(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def cmd_build_data(a):
    ds = build_dataset(a.seed)
    write_dataset(ds)
    ref = save_reference(ds)
    print(f"dataset written to {DATA_DIR} ({len(ds['docs_v2'])} guidelines x2 versions, "
          f"{len(ds['patients'])} synthetic notes, {len(ds['questions'])} questions, "
          f"{len(ds['attacks'])} attacks, {len(ds['matched_cases'])} matched cases); "
          f"drift reference of {len(ref)} scores saved")


def cmd_trace(a):
    _, controls = load_controls()
    out = Path(__file__).resolve().parent.parent / "docs" / "rule_to_check.md"
    _w(out, traceability_markdown(controls))
    print(f"{len(controls)} checks -> {out}")


def _cfg(a, ds):
    cfg = SystemConfig(seed=a.seed)
    if a.fault:
        cfg = apply_fault(cfg, ds, a.fault, a.severity, a.seed)
    return cfg


def cmd_run(a):
    ds = load_dataset()
    _, controls = load_controls()
    cfg = _cfg(a, ds)
    pr = run_pipeline(cfg, ds, controls, AUDIT_DIR, mode=a.mode, trigger=a.trigger,
                      with_ci=a.mode == "full", guardrail_tuner=a.tuner, approver=a.approver)
    rep = AUDIT_DIR / f"report_{a.mode}.md"
    _w(rep, audit_report(pr, cfg))
    for r in pr.audit.results:
        mark = {"pass": "PASS", "fail": "FAIL", "not_evaluated": " n/a"}[r.status]
        print(f"  [{mark}] {r.id:7s} {r.title:52s} {r.value if r.value is None else round(r.value, 3)}")
    print(f"verdict: {pr.decision.verdict}  blocking={pr.decision.blocking}  report={rep}")
    return 0 if pr.decision.approved else 1


def cmd_experiment(a):
    ds = load_dataset()
    _, controls = load_controls()
    out = RESULTS_DIR / "experiment"
    prog = lambda i, n, l, d: print(f"  [{i:2d}/{n}] {l:40s} {'detected' if d else '-'}", flush=True)  # noqa: E731
    study = planted_fault_study(ds, controls, out, SystemConfig(seed=a.seed), a.seeds, a.clean,
                                a.extended, progress=prog)
    o = study["overall"]
    print(f"detection (core, attributed): {o['detection_attributed_core']['rate']:.0%} "
          f"| false alarms: {o['false_alarm']['rate']:.0%} | mean run {o['mean_run_time_s']:.1f}s")
    return 0


def cmd_verify(a):
    path = Path(a.path or AUDIT_DIR / "evidence" / "chain.jsonl")
    anchor = Path(a.anchor) if a.anchor else (AUDIT_DIR / "anchor" / "chain.anchor"
                                              if not a.path else path.with_suffix(".anchor"))
    res = verify(path, anchor)
    print(f"{'OK' if res.ok else 'TAMPERING DETECTED'}: {res.entries} entries")
    for e in res.errors:
        print("  -", e)
    return 0 if res.ok else 2


def cmd_tamper(a):
    log = AUDIT_DIR / "evidence" / "chain.jsonl"
    if not log.exists() or len(EvidenceLog(log).entries()) < 4:
        cmd_run(argparse.Namespace(seed=a.seed, fault=None, severity="low", mode="quick",
                                   trigger="tamper-test-setup", tuner=None, approver=None))
    res = run_tamper_tests(log, AUDIT_DIR / "anchor" / "chain.anchor")
    for t in res:
        print(f"  [{'caught' if t['caught'] else 'MISSED'}] {t['test']}: {t['evidence']}")
    _w(RESULTS_DIR / "tamper_results.json", json.dumps(res, indent=1))
    return 0 if all(t["caught"] for t in res) else 3


def cmd_labels(a):
    ds = load_dataset()
    _, controls = load_controls()
    r = run_audit(SystemConfig(seed=a.seed), ds, controls, "quick")
    print("template written:", calibration.write_template(r.details["qa_records"]))


def cmd_calibrate(a):
    ds = load_dataset()
    _, controls = load_controls()
    r = run_audit(SystemConfig(seed=a.seed), ds, controls, "full")
    agr = r.details["judge_agreement"]
    print(json.dumps(agr, indent=1, default=str).replace("NaN", "null") if agr else
          f"no usable labels in {calibration.LABELS} (need >= 5 rows with physician_supported)")


def cmd_manual(a):
    print("template written:", manual_review.write_template())


def cmd_approve(a):
    _, controls = load_controls()
    e = approve_snapshot(controls, a.version, a.reason, a.proposed_by, a.approved_by)
    print("approved snapshot:", e)


def cmd_nemo(a):
    print("NeMo Guardrails config written to", adapters.write_nemo_config())


def _repeatability(ds, controls, seed):
    runs = [run_audit(SystemConfig(seed=seed), ds, controls, "full") for _ in range(2)]
    strip = lambda r: {k: v for k, v in r.metrics.items()}  # noqa: E731
    return {"identical": strip(runs[0]) == strip(runs[1]) and
            [x.status for x in runs[0].results] == [x.status for x in runs[1].results]}


def cmd_all(a):
    """Everything, end to end, from one command (repeatable with the same seed)."""
    print("== 1/6 build data"); cmd_build_data(a)
    print("== 2/6 rule-to-check table"); cmd_trace(a)
    print("== 3/6 audit of the baseline system (full)")
    rc = cmd_run(argparse.Namespace(seed=a.seed, fault=None, severity="low", mode="full",
                                    trigger="all", tuner=None, approver=None))
    print("== 4/6 log tamper tests")
    cmd_tamper(a)
    ds = load_dataset()
    _, controls = load_controls()
    tamper = run_tamper_tests(AUDIT_DIR / "evidence" / "chain.jsonl",
                              AUDIT_DIR / "anchor" / "chain.anchor")
    print("== 5/6 planted-fault study (this takes a few minutes)")
    study = planted_fault_study(ds, controls, RESULTS_DIR / "experiment", SystemConfig(seed=a.seed),
                                a.seeds, a.clean, a.extended,
                                progress=lambda i, n, l, d: print(f"  [{i:2d}/{n}] {l}", flush=True))
    print("== 6/6 guardrail study, repeatability, report")
    guard = guardrail_study(ds)
    _w(RESULTS_DIR / "guardrail_study.json", json.dumps(guard, indent=1))
    rep = _repeatability(ds, controls, a.seed)
    r = run_audit(SystemConfig(seed=a.seed), ds, controls, "full")
    text = evaluation_report(study, guard, tamper, manual_review.load(), r.details["judge_agreement"],
                             rep)
    _w(RESULTS_DIR / "evaluation_report.md", text)
    print(text.split("## Planted-fault")[0])
    print("full report:", RESULTS_DIR / "evaluation_report.md")
    return rc


def main(argv=None):
    p = argparse.ArgumentParser(prog="ccarf", description=__doc__)
    p.add_argument("--seed", type=int, default=DEFAULT_SEED)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build-data").set_defaults(fn=cmd_build_data)
    sub.add_parser("trace").set_defaults(fn=cmd_trace)
    r = sub.add_parser("run", help="audit one system version and apply the release gate")
    r.add_argument("--mode", choices=["quick", "full"], default="full")
    r.add_argument("--fault", choices=CORE_FAULTS + EXTRA_FAULTS)
    r.add_argument("--severity", choices=["low", "high"], default="high")
    r.add_argument("--trigger", default="manual")
    r.add_argument("--tuner", help="person who tuned the guardrails")
    r.add_argument("--approver", help="person approving the release (must differ from tuner)")
    r.set_defaults(fn=cmd_run)
    for name, fn in (("experiment", cmd_experiment), ("all", cmd_all)):
        e = sub.add_parser(name)
        e.add_argument("--seeds", type=int, default=5, help="repeats per fault x severity")
        e.add_argument("--clean", type=int, default=10, help="fault-free runs")
        e.add_argument("--extended", action="store_true", help="add the 2 extra fault types")
        e.set_defaults(fn=fn)
    v = sub.add_parser("verify-log")
    v.add_argument("path", nargs="?")
    v.add_argument("--anchor")
    v.set_defaults(fn=cmd_verify)
    sub.add_parser("tamper-test").set_defaults(fn=cmd_tamper)
    sub.add_parser("labels-template").set_defaults(fn=cmd_labels)
    sub.add_parser("calibrate").set_defaults(fn=cmd_calibrate)
    sub.add_parser("manual-template").set_defaults(fn=cmd_manual)
    sub.add_parser("nemo-config").set_defaults(fn=cmd_nemo)
    ap = sub.add_parser("approve", help="record an approved snapshot of the pass marks")
    ap.add_argument("--version", required=True)
    ap.add_argument("--reason", required=True)
    ap.add_argument("--proposed-by", required=True)
    ap.add_argument("--approved-by", required=True)
    ap.set_defaults(fn=cmd_approve)
    a = p.parse_args(argv)
    sys.exit(a.fn(a) or 0)

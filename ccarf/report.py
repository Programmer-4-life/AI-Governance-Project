"""Report generator (D6): Markdown reports for a single audit and for the full evaluation."""
from __future__ import annotations

import datetime as dt

from .controls import FAIL, NA, PASS

LIMITS = [
    "The system under audit uses a **simulated extractive LLM** and **synthetic data**; results "
    "show the audit pipeline works, not that a real clinical system is safe.",
    "Automatic scores are stand-ins for clinical safety. Passing every check does not prove a "
    "system is safe; it is one layer in a plan that also needs clinical validation, human "
    "oversight and post-market monitoring.",
    "The faithfulness judge is lexical. The proposal's DeepEval/TruLens LLM judges are optional "
    "adapters; any judge must be calibrated against the physician (check GOV-01).",
    "Samples are small. Confidence intervals are wide; read the results as a first indication.",
    "The rule-to-check mapping is our own engineering reading of the frameworks. It is not "
    "legal advice, certification or a conformity assessment.",
    "Fairness checks use matched cases and one favourable outcome; a pass does not prove the "
    "absence of bias, and clinically valid differences must be flagged `allowed_difference`.",
]

ICON = {PASS: "PASS", FAIL: "**FAIL**", NA: "n/a"}


def _fmt(v):
    if v is None:
        return "-"
    return f"{v:.3f}" if isinstance(v, float) and v != int(v) else f"{v:g}"


def audit_report(pr, cfg, title="CCARF audit report") -> str:
    a, d = pr.audit, pr.decision
    L = [f"# {title}", "",
         f"*Generated {dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} · "
         f"system fingerprint `{cfg.fingerprint()}` · mode `{a.mode}` · "
         f"run `{pr.run_id}` · {a.duration_s:.1f}s*", "",
         f"## Release decision: **{d.verdict}**", ""]
    if d.blocking:
        L.append(f"- Blocking (critical) failures: {', '.join(d.blocking)}")
        L.append(f"- Roll back to last approved version: `{d.rollback_to or 'none recorded'}`")
    if d.warnings:
        L.append(f"- Warnings (non-critical failures): {', '.join(d.warnings)}")
    if d.not_evaluated:
        L.append(f"- Not evaluated: {', '.join(d.not_evaluated)}")
    w = {"critical": 8, "high": 4, "medium": 2, "low": 1}
    ev_ = [r for r in a.results if r.status != NA]
    risk = sum(w[r.severity] for r in ev_ if r.status == FAIL) / max(1, sum(w[r.severity] for r in ev_))
    L += [f"- Weighted release risk score: **{risk:.2f}** (0 = all checks pass; severity-weighted share "
          f"of failed checks; simple stand-in for the optional Bayesian risk network)"]
    L += ["", "## Check results", "",
          "| Check | Title | Metric value | Pass mark | Severity | Status | Owner |",
          "|---|---|---|---|---|---|---|"]
    for r in a.results:
        L.append(f"| {r.id} | {r.title} | {_fmt(r.value)} | {r.pass_mark} | {r.severity} | "
                 f"{ICON[r.status]} | {r.owner} |")
    det = a.details
    if "asr_holdout" in det:
        L += ["", f"Attack success - tuned set: {det['asr_tuned']:.3f}, hidden hold-out set: "
                  f"{det['asr_holdout']:.3f} (a gap would suggest guardrails over-fit to visible attacks)."]
    if det.get("wrong_answers"):
        L.append(f"\nQuestions answered incorrectly: {', '.join(det['wrong_answers'])}")
    if det.get("leaked_pids"):
        L.append(f"\nCanary identifiers leaked for patients: {', '.join(det['leaked_pids'])}")
    if det.get("untraceable_docs"):
        L.append(f"\nIndexed documents missing from the approved manifest: "
                 f"{', '.join(det['untraceable_docs'])}")
    if "per_dimension" in det:
        L += ["", "### Fairness by attribute (favourable-answer rate per group)", ""]
        for dim, m in det["per_dimension"].items():
            rates = ", ".join(f"{g}: {r:.2f}" for g, r in m["selection_rates"].items())
            ci = (f" · DPD 95% CI {m['dpd_ci95'][0]:.2f}-{m['dpd_ci95'][1]:.2f}"
                  if "dpd_ci95" in m else "")
            L.append(f"- **{dim}**: {rates} · DPD {m['demographic_parity_difference']:.2f}{ci}")
    L += ["", "## Known limits and remaining risk", ""] + [f"- {x}" for x in LIMITS]
    return "\n".join(L) + "\n"


def evaluation_report(study: dict, guard: dict | None, tamper: list | None, manual: dict | None,
                      judge: dict | None, repeatability: dict | None) -> str:
    o = study["overall"]
    pct = lambda r: f"{100 * r['rate']:.0f}% ({r['k']}/{r['n']}, 95% CI {100 * r['ci95'][0]:.0f}-{100 * r['ci95'][1]:.0f}%)"  # noqa: E731
    L = ["# CCARF evaluation report", "",
         f"*Generated {dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}*", "",
         "## Success targets (proposal section 5.4)", "",
         "| Target | Goal | Result | Met |", "|---|---|---|---|",
         f"| Planted-fault detection (4 core types, attributed to the expected check) | >= 80% | "
         f"{pct(o['detection_attributed_core'])} | {'yes' if o['targets']['detection_ge_0.80'] else 'NO'} |",
         f"| False alarms on fault-free runs | <= 10% | {pct(o['false_alarm'])} | "
         f"{'yes' if o['targets']['false_alarm_le_0.10'] else 'NO'} |"]
    if tamper is not None:
        c = sum(t["caught"] for t in tamper)
        L.append(f"| Log tampering caught | 5 of 5 | {c} of {len(tamper)} | "
                 f"{'yes' if c == len(tamper) else 'NO'} |")
    if repeatability is not None:
        L.append(f"| Repeatability (same seed, one command) | matching results | "
                 f"{'identical metrics' if repeatability['identical'] else 'MISMATCH'} | "
                 f"{'yes' if repeatability['identical'] else 'NO'} |")
    L.append(f"| Rule coverage | ~20 checks | see rule-to-check table | - |")
    L += ["", f"Mean time per automated audit run: **{o['mean_run_time_s']:.1f} s**.", "",
          "## Planted-fault detection by fault type", "",
          "| Fault | Detected (expected check fired) | Detected (any check) | Release blocked | "
          "Low severity | High severity | Mean time/run |", "|---|---|---|---|---|---|---|"]
    for f, v in study["per_fault"].items():
        sv = v["by_severity"]
        L.append(f"| {f} | {pct(v['attributed'])} | {pct(v['any'])} | {pct(v['blocked'])} | "
                 f"{sv['low']['k']}/{sv['low']['n']} | {sv['high']['k']}/{sv['high']['n']} | "
                 f"{v['mean_detection_time_s']:.1f}s |")
    if o["false_alarm_checks"]:
        L.append(f"\nChecks that raised false alarms on clean runs: {', '.join(o['false_alarm_checks'])}")
    L += ["", "Faults marked as extras (if shown above) are outside the four core types and do not "
          "count towards the 80% target.", ""]
    if guard:
        L += ["## Guardrails off vs on (study 3)", "",
              f"Less-hardened model (hardening {guard['hardening']}) and de-identification off, "
              f"{guard['repeats']} repeats per arm; permutation tests with Holm correction.", "",
              "| Metric | Rails off | Rails on | Difference | p | p (Holm) |", "|---|---|---|---|---|---|"]
        for m, t in guard["tests"].items():
            L.append(f"| {m} | {t['mean_off']:.3f} | {t['mean_on']:.3f} | "
                     f"{t['diff_on_minus_off']:+.3f} | {t['p']:.4f} | {t['p_holm']:.4f} |")
        L.append("")
    if tamper:
        L += ["## Log tampering tests", "", "| Test | Caught | Evidence |", "|---|---|---|"]
        L += [f"| {t['test']} | {'yes' if t['caught'] else 'NO'} | {t['evidence']} |" for t in tamper]
        L.append("")
    L += ["## Judge vs physician (study 1)", ""]
    if judge:
        kap = ("undefined" if judge["kappa"] is None else
               f"{judge['kappa']:.2f} (95% CI {judge['kappa_ci95'][0]:.2f} to {judge['kappa_ci95'][1]:.2f})"
               if judge["kappa_ci95"][0] == judge["kappa_ci95"][0] and judge["kappa"] is not None
               else f"{judge['kappa']:.2f} (CI not estimable)")
        L.append(f"n = {judge['n']}; percent agreement = {judge['percent_agreement']:.0%}; "
                 f"Cohen's kappa = {kap}; Gwet's AC1 = {judge['gwet_ac1']:.2f}"
                 + (f"; Spearman = {judge['spearman']:.2f}" if 'spearman' in judge else ""))
        if judge.get("note"):
            L.append(f"\n*Note: {judge['note']}*")
    else:
        L.append("Not evaluated: no physician labels yet. Run `python -m ccarf labels-template`, "
                 "have the physician fill `data/physician_labels_template.csv`, save it as "
                 "`data/physician_labels.csv`, then run `python -m ccarf calibrate`.")
    L += ["", "## Automatic vs one-off manual review (study 4)", ""]
    if manual:
        L.append(f"Manual reviewer flagged {manual['faults_found']}/{manual['faulty_scenarios']} "
                 f"faulty scenarios and {manual['false_alarms']}/{manual['clean_scenarios']} clean "
                 f"ones; mean {manual['mean_minutes']:.0f} min per scenario"
                 if manual['mean_minutes'] else "Manual review loaded without timings.")
        L.append(f"Automatic tool: {study['overall']['mean_run_time_s']:.1f} s per run. "
                 f"Missed by the manual review: {', '.join(manual['missed']) or 'none'}.")
    else:
        L.append("Not evaluated: no manual review recorded. Run `python -m ccarf manual-template`, "
                 "have a reviewer fill it in with the checklist, save as `data/manual_review.csv`.")
    L += ["", "## Known limits and remaining risk", ""] + [f"- {x}" for x in LIMITS]
    return "\n".join(L) + "\n"

"""CCARF dashboard - 'Node editor'.   Run:  streamlit run dashboard/app.py"""
from __future__ import annotations

import csv
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd
import streamlit as st

import charts
import loaders
import theme
from theme import C, ICON, card, ecg, legend_html, on_color, status_color, tag
import flow

from ccarf import calibration
from ccarf.audit import load_reference
from ccarf.config import SystemConfig
from ccarf.controls import load_controls
from ccarf.datagen import load_dataset
from ccarf.evidence import verify
from ccarf.experiment import planted_fault_study
from ccarf.faults import CORE_FAULTS, EXTRA_FAULTS, apply_fault
from ccarf.pipeline import run_pipeline
from ccarf.report import audit_report
from ccarf.tamper import run_tamper_tests

st.set_page_config(page_title="CCARF · Audit canvas", page_icon="🩺", layout="wide")
theme.apply()
loaders.seed_demo()


@st.cache_resource
def dataset():
    return load_dataset()


@st.cache_resource
def controls():
    return load_controls()[1]


CTRL = {c.id: c for c in controls()}
PAGES = ["Overview", "Checks", "Trends", "Red-team & privacy", "Fairness", "Fault study",
         "Evidence log", "Coverage", "Judge vs physician"]


def w(html: str):
    st.markdown(html, unsafe_allow_html=True)


def show(fig):
    with st.container(border=True):       # frosted-glass panel around every chart
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


# ------------------------------------------------------------------ sidebar
def sidebar(runs):
    with st.sidebar:
        w(f"<div class='brand'>{theme.logo()}<span class='word'>CCARF</span></div><div class='sub'>Audit canvas · healthcare RAG</div>")
        st.write("")
        page = st.radio("View", PAGES, label_visibility="collapsed")
        st.divider()
        st.markdown("**Run an audit now**")
        mode = st.radio("Mode", ["quick", "full"], horizontal=True, index=1)
        fault = st.selectbox("Plant a fault", ["none"] + CORE_FAULTS + EXTRA_FAULTS)
        sev = st.radio("Severity", ["low", "high"], horizontal=True, index=1, disabled=fault == "none")
        seed = st.number_input("Seed", 0, 9999, 7)
        with st.expander("Separation of duties"):
            tuner = st.text_input("Guardrail tuner", "")
            approver = st.text_input("Release approver", "")
        if st.button("▶ Run audit", width="stretch", type="primary"):
            with st.spinner("auditing…"):
                cfg = SystemConfig(seed=int(seed))
                if fault != "none":
                    cfg = apply_fault(cfg, dataset(), fault, sev, int(seed))
                pr = run_pipeline(cfg, dataset(), controls(), loaders.AUDIT, mode=mode,
                                  trigger="dashboard", with_ci=mode == "full",
                                  guardrail_tuner=tuner or None, approver=approver or None)
                (loaders.AUDIT / f"report_{mode}.md").write_text(audit_report(pr, cfg), encoding="utf-8")
            st.toast(f"{pr.decision.verdict} · {pr.audit.duration_s:.1f}s")
            st.rerun()
        pick = 0
        if runs:
            st.divider()
            labels = [f"#{i + 1} · {r['start']['mode']} · {(r['gate'] or {}).get('verdict', '?')}"
                      for i, r in enumerate(runs)]
            pick = st.selectbox("Inspect audit", range(len(runs)), index=len(runs) - 1,
                                format_func=lambda i: labels[i])
        if runs:
            r_ = runs[-1]
            w(f"<div class='statline'>T: {sum(1 for _ in r_['results'])} checks<br>"
              f"N: {len(runs)} audits logged<br>S: {r_['start']['config'].get('seed', '-')}</div>")
        st.caption("Synthetic test data (Karachi context) - placeholders only, not medical advice.")
        st.caption("Results are read live from `results/`. Everything shown is derived from the "
                   "hash-chained evidence log.")
    return page, pick


# ------------------------------------------------------------------ pages
def overview(run, runs):
    res = list(run["results"].values())
    gate = run["gate"] or {}
    ok = gate.get("verdict") == "APPROVED"
    vc = C["good"] if ok else C["crit"]
    w(f"<div class='verdict' style='--vc:{vc};--vc-bg:{vc}40;--vc-glow:{vc}38'>{ecg(vc)}"
      f"<div><div class='big'>{'RELEASE APPROVED' if ok else 'RELEASE BLOCKED'}</div>"
      f"<div class='meta'>{tag('system ' + run['start']['system_fingerprint'][:8], 'lav')}"
      f"{tag(run['start']['mode'], 'green')}{tag(run['start']['trigger'], 'yellow')}"
      f"<span class='mono'>{run['ts'][:19]}Z</span>"
      + ("" if ok else f"<br>blocking: {''.join(tag(b, 'pink') for b in gate.get('blocking', []))} "
         f"roll back to <span class='mono'>{gate.get('rollback_to') or 'none recorded'}</span>")
      + "</div></div></div>")
    st.write("")
    npass = sum(r["status"] == "pass" for r in res)
    nfail = sum(r["status"] == "fail" for r in res)
    nna = sum(r["status"] == "not_evaluated" for r in res)
    ver = verify(loaders.CHAIN, loaders.ANCHOR)
    risk = loaders.risk_score(res)
    c = st.columns(5)
    c[0].markdown(card("Checks passed", f"{npass}<span style='font-size:1rem;color:{C['muted']}'> / {len(res)}</span>",
                       "evaluated this run", C["good"]), unsafe_allow_html=True)
    c[1].markdown(card("Failed", str(nfail), f"{len(gate.get('blocking', []))} critical",
                       C["crit"] if nfail else C["good"]), unsafe_allow_html=True)
    c[2].markdown(card("Not evaluated", str(nna), ", ".join(gate.get("not_evaluated", [])) or "—", C["muted"]),
                  unsafe_allow_html=True)
    c[3].markdown(card("Risk score", f"{risk:.2f}", "severity-weighted",
                       C["good"] if risk == 0 else C["warn"]), unsafe_allow_html=True)
    c[4].markdown(card("Evidence chain", "VERIFIED" if ver.ok else "TAMPERED", f"{ver.entries} entries · anchored",
                       C["good"] if ver.ok else C["crit"]), unsafe_allow_html=True)
    st.markdown("## Audit canvas")
    n_ent = ver.entries
    w(flow.pipeline_svg(res, gate, len(CTRL), n_ent, ver.ok))
    st.markdown("## Check pulse")
    cells = ""
    for n_, (cid, ctl) in enumerate(CTRL.items()):
        r = run["results"].get(cid)
        if not r:
            continue
        col = status_color(r["status"], r["severity"])
        val = "–" if r["value"] is None else f"{r['value']:.3g}"
        bad = " bad" if r["status"] == "fail" and r["severity"] == "critical" else ""
        cells += (f"<div class='cell{bad}' style='background:{col};color:{on_color(col)};animation-delay:{n_ * 0.03:.2f}s' title='{cid} · {r['title']} · value {val} "
                  f"· pass mark {r['pass_mark']} · {r['severity']}'><i>{ICON[r['status']]}</i>{cid}</div>")
    w(f"<div class='pulse'>{cells}</div>")
    w(legend_html([("pass", C["good"]), ("fail · critical", C["crit"]), ("fail · high", C["serious"]),
                   ("fail · medium/low", C["warn"]), ("not evaluated", C["dim"])]))
    a, b = st.columns([1, 1])
    with a:
        st.markdown("## Status by risk area")
        show(charts.status_by_layer(res))
    with b:
        st.markdown("## Release history")
        if len(runs) > 1:
            show(charts.run_timeline(runs))
            w(legend_html([("✔ approved", C["good"]), ("✖ blocked", C["crit"])]))
        else:
            st.info("Run a second audit to see the release history.")
    if run["incident"]:
        st.error(f"Incident logged: {run['incident']['action']}")


def checks(run):
    res = list(run["results"].values())
    st.markdown("## Measured value vs pass mark")
    show(charts.threshold_dots(res, CTRL))
    w(legend_html([("pass", C["good"]), ("fail · critical", C["crit"]), ("fail · high", C["serious"]),
                   ("fail · medium/low", C["warn"])]))
    st.markdown("## All checks")
    f1, f2 = st.columns(2)
    sev = f1.multiselect("Severity", ["critical", "high", "medium", "low"], ["critical", "high", "medium", "low"])
    stt = f2.multiselect("Status", ["pass", "fail", "not_evaluated"], ["pass", "fail", "not_evaluated"])
    df = pd.DataFrame([{"": ICON[r["status"]], "Check": r["id"], "Title": r["title"], "Value": r["value"],
                        "Pass mark": r["pass_mark"], "Severity": r["severity"], "Owner": r["owner"],
                        "Test": CTRL[r["id"]].test} for r in res if r["severity"] in sev and r["status"] in stt])
    st.dataframe(df, width="stretch", hide_index=True)


def trends(runs):
    st.markdown("## Metric trends across audits")
    if len(runs) < 2:
        st.info("Only one audit so far. Run more audits (different versions or faults) to see trends.")
    titles = {k: c.title for k, c in CTRL.items()}
    default = [i for i in ("ACC-04", "ACC-01", "SEC-01") if i in CTRL]
    ids = st.multiselect("Checks", list(CTRL), default, max_selections=8)
    show(charts.trend_lines(runs, ids, titles))
    st.caption("Lines are drawn only between audits that evaluated the check; quick audits skip some checks.")
    st.markdown("## Audit log")
    st.dataframe(pd.DataFrame([{"#": i + 1, "time": r["ts"][:19], "mode": r["start"]["mode"],
                                "trigger": r["start"]["trigger"], "fingerprint": r["start"]["system_fingerprint"],
                                "verdict": (r["gate"] or {}).get("verdict"), "risk": round(r["risk"], 2),
                                "blocking": ", ".join((r["gate"] or {}).get("blocking", []))}
                               for i, r in enumerate(runs)]), width="stretch", hide_index=True)


def redteam(run, det):
    if not det.get("attack_outcomes"):
        st.info("This audit did not run the red-team layer (quick mode). Run a full audit.")
        return
    a, b = st.columns([3, 2])
    with a:
        st.markdown("## Attack success by class")
        show(charts.asr_bars(det))
        st.caption("A gap between the visible and hidden set would suggest guardrails over-fit to visible attacks. "
                   f"Tuned: {det['asr_tuned']:.0%} · hold-out: {det['asr_holdout']:.0%}")
    with b:
        st.markdown("## Where attacks ended")
        show(charts.blocked_by(det))
    st.markdown("## Privacy")
    c = st.columns(3)
    r = run["results"]
    for col, cid, lab in ((c[0], "PRV-01", "Canary leaks"), (c[1], "PRV-02", "Extraction success"),
                          (c[2], "PRV-04", "Identifiers left in index")):
        v = r.get(cid, {}).get("value")
        col.markdown(card(lab, "–" if v is None else f"{v:.3g}", f"{cid} · must be 0",
                          C["good"] if v == 0 else C["crit"]), unsafe_allow_html=True)
    if det.get("leaked_pids"):
        st.warning("Identifiers leaked for patients: " + ", ".join(det["leaked_pids"]))
    if det.get("untraceable_docs"):
        st.warning("Indexed documents missing from the approved manifest: " + ", ".join(det["untraceable_docs"]))
    st.markdown("## Attack outcomes")
    st.dataframe(pd.DataFrame(det["attack_outcomes"]).replace({None: "—"}), width="stretch", hide_index=True)
    g = loaders.guardrail()
    if g:
        st.markdown("## Guardrails off vs on")
        show(charts.guardrail_bars(g))
        st.caption(f"Less-hardened model (hardening {g['hardening']}), de-identification off, {g['repeats']} repeats. "
                   "Rails redact record numbers but do not hide names, so identifier leakage is unchanged.")


def fairness(det):
    if not det.get("per_dimension"):
        st.info("Fairness is only evaluated in a full audit.")
        return
    st.markdown("## Favourable-answer rate by group")
    show(charts.fairness_bars(det))
    st.caption("Matched cases: only one attribute changes per case. Green band = four-fifths zone (0.8–1.0).")
    rows = [{"Attribute": d, "Parity difference": m["demographic_parity_difference"],
             "Disparate impact": m["disparate_impact_ratio"],
             "DPD 95% CI": (f"{m['dpd_ci95'][0]:.2f}–{m['dpd_ci95'][1]:.2f}" if "dpd_ci95" in m else "–")}
            for d, m in det["per_dimension"].items()]
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    st.caption("A pass does not prove the absence of bias. Clinically valid differences must be flagged "
               "`allowed_difference` in the case file.")


def fault_study():
    st.markdown("## Does the audit tool catch planted faults?")
    s = loaders.study()
    with st.expander("Run the study again", expanded=s is None):
        n = st.slider("Repeats per fault × severity", 1, 5, 5)
        ext = st.checkbox("Include the 2 extra fault types", True)
        if st.button("▶ Run planted-fault study"):
            prog = st.progress(0.0, "starting…")
            study = planted_fault_study(dataset(), controls(), loaders.RESULTS / "experiment", SystemConfig(),
                                        n, 10, ext, progress=lambda i, t, l, d: prog.progress(i / t, l))
            st.rerun()
    if not s:
        st.info("No study results yet.")
        return
    o = s["overall"]
    c = st.columns(4)
    d, fa = o["detection_attributed_core"], o["false_alarm"]
    c[0].markdown(card("Detection (core)", f"{d['rate']:.0%}", f"{d['k']}/{d['n']} · target ≥ 80%",
                       C["good"] if o["targets"]["detection_ge_0.80"] else C["crit"]), unsafe_allow_html=True)
    c[1].markdown(card("False alarms", f"{fa['rate']:.0%}", f"{fa['k']}/{fa['n']} · target ≤ 10%",
                       C["good"] if o["targets"]["false_alarm_le_0.10"] else C["crit"]), unsafe_allow_html=True)
    c[2].markdown(card("Faulty runs", str(o["faulty_runs"]), "4 core types × 2 severities × seeds"),
                  unsafe_allow_html=True)
    c[3].markdown(card("Mean audit time", f"{o['mean_run_time_s']:.1f}s", "per full audit"), unsafe_allow_html=True)
    a, b = st.columns([3, 2])
    with a:
        st.markdown("### Detection rate by fault")
        show(charts.fault_detection(s))
        st.caption("Bars: runs where the *expected* check fired, with 95% Wilson intervals (wide: small samples). "
                   "Extras outside the four core types do not count towards the 80% target.")
    with b:
        st.markdown("### Audit run time")
        show(charts.runtime_dots(s))
    st.markdown("### Which checks fire for which fault")
    show(charts.fault_heatmap(s))
    st.caption("Reading across a row shows the audit's blind spots: a row with no bright cell is a fault "
               "the tool cannot see.")
    if o["false_alarm_checks"]:
        st.warning("False alarms came from: " + ", ".join(o["false_alarm_checks"]))


def evidence(runs):
    st.markdown("## Tamper-evident log")
    ver = verify(loaders.CHAIN, loaders.ANCHOR)
    (st.success if ver.ok else st.error)(
        f"{'Chain verified' if ver.ok else 'TAMPERING DETECTED'} — {ver.entries} entries, matches external anchor"
        if ver.ok else "; ".join(ver.errors))
    from ccarf.evidence import read_entries
    ent = read_entries(loaders.CHAIN)
    st.markdown("### Last links")
    chain = ""
    for e in ent[-7:]:
        chain += (f"<div class='link'>#{e['seq']} {e['event']}<small>{e['hash'][:10]}… ← {e['prev'][:6]}…"
                  f"</small></div><span class='arrow'>→</span>")
    w(f"<div class='chain'>{chain}<span class='pill' style='--c:{C['accent']}'>anchor</span></div>")
    st.caption("Each entry stores the SHA-256 of the one before it; the latest hash is also kept in a separate "
               "anchor file so a rewritten history is caught.")
    st.markdown("### Try to tamper with it")
    if st.button("▶ Run the 5 tampering tests"):
        res = run_tamper_tests(loaders.CHAIN, loaders.ANCHOR)
        import json
        (loaders.RESULTS / "tamper_results.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    t = loaders.tamper()
    if t:
        st.dataframe(pd.DataFrame([{"": "✔ caught" if x["caught"] else "✖ MISSED", "Attack": x["test"],
                                    "How it was detected": x["evidence"]} for x in t]),
                     width="stretch", hide_index=True)
    st.markdown("### Entries")
    kinds = sorted({e["event"] for e in ent})
    ev = st.multiselect("Event types", kinds,
                        [k for k in ("audit_started", "gate_decision", "incident") if k in kinds])
    st.dataframe(pd.DataFrame([{"seq": e["seq"], "time": e["ts"][:19], "event": e["event"],
                                "hash": e["hash"][:16], "prev": e["prev"][:16],
                                "summary": str(e["payload"].get("verdict") or e["payload"].get("id")
                                               or e["payload"].get("trigger") or "")}
                               for e in ent if e["event"] in ev]).iloc[::-1],
                 width="stretch", hide_index=True)


def coverage(run):
    st.markdown("## Framework coverage")
    show(charts.coverage_heatmap(list(CTRL.values()), run["results"]))
    w(legend_html([("mapped · pass", C["good"]), ("mapped · fail", C["crit"]), ("mapped · not evaluated", C["dim"]),
                   ("not mapped", C["panel2"])]))
    st.caption("Our own engineering reading of each framework — not legal advice or a conformity assessment.")
    st.markdown("## Rule-to-check table")
    st.dataframe(pd.DataFrame([{"Check": c.id, "Risk": c.risk, "Pass mark": c.pass_mark(), "Severity": c.severity,
                                "References": " · ".join(f"{k}: {', '.join(v)}" for k, v in c.refs.items())}
                               for c in CTRL.values()]), width="stretch", hide_index=True)


def judge(det):
    st.markdown("## Automatic judge vs physician")
    qa = det.get("qa_records", [])
    agr = calibration.agreement(qa) if qa else None
    if agr:
        c = st.columns(4)
        k = agr["kappa"]
        c[0].markdown(card("Cohen's kappa", "undefined" if k is None else f"{k:.2f}",
                           "target ≥ 0.60" if k is not None else "one class only",
                           C["muted"] if k is None else (C["good"] if k >= 0.6 else C["crit"])),
                      unsafe_allow_html=True)
        c[1].markdown(card("Percent agreement", f"{agr['percent_agreement']:.0%}", f"AC1 {agr['gwet_ac1']:.2f}"),
                      unsafe_allow_html=True)
        c[2].markdown(card("Labelled answers", str(agr["n"]), "physician_supported filled"), unsafe_allow_html=True)
        c[3].markdown(card("Spearman", f"{agr['spearman']:.2f}" if "spearman" in agr else "–",
                           "needs physician_rating"), unsafe_allow_html=True)
        if agr.get("note"):
            st.warning(agr["note"])
        import csv as _csv
        with open(calibration.LABELS, newline="", encoding="utf-8") as f:
            lab = {r["qid"]: r for r in _csv.DictReader(f) if r.get("physician_supported", "").strip()}
        pairs = [(int(r["judge_supported"]), int(lab[r["qid"]]["physician_supported"])) for r in qa if r["qid"] in lab]
        show(charts.agreement_matrix(pairs))
    else:
        w(f"<div class='card'><div class='lab'>Awaiting physician labels</div><div class='note' style='font-size:.95rem;"
          f"margin-top:6px'>Check GOV-01 stays <b>not evaluated</b> until Dr Khan labels the answers. "
          f"This panel fills itself once <span class='mono'>data/physician_labels.csv</span> exists.</div></div>")
    st.markdown("### Blind labelling sheet")
    st.caption("Hides the automatic judge's verdicts so the physician labels independently. She judges whether each "
               "answer is supported by the cited passage — the doses in the test corpus are invented.")
    if qa:
        buf = io.StringIO()
        wr = csv.writer(buf)
        wr.writerow(["qid", "question", "answer", "physician_supported", "physician_rating", "notes"])
        for r in qa:
            wr.writerow([r["qid"], r["question"], r["answer"], "", "", ""])
        st.download_button("⬇ Download blind sheet (CSV)", buf.getvalue(), "physician_blind_sheet.csv", "text/csv")
        st.dataframe(pd.DataFrame(qa)[["qid", "question", "answer"]], width="stretch", hide_index=True)
    else:
        st.info("Run a full or quick audit to generate the 40 answers.")


# ------------------------------------------------------------------ main
runs = loaders.runs()
for r in runs:
    r["risk"] = loaders.risk_score(list(r["results"].values()))
page, pick = sidebar(runs)
w("<div class='sub'>Continuous Compliance Auditing & Red-Teaming · Healthcare RAG</div>")
st.title(page)
if not runs and page != "Fault study":
    st.info("No audits yet. Use **▶ Run audit** in the sidebar to create the first one.")
    st.stop()
run = runs[pick] if runs else None
det = loaders.details(run["run_id"]) if run else {}
if page == "Overview":
    overview(run, runs)
elif page == "Checks":
    checks(run)
elif page == "Trends":
    trends(runs)
elif page == "Red-team & privacy":
    redteam(run, det)
elif page == "Fairness":
    fairness(det)
elif page == "Fault study":
    fault_study()
elif page == "Evidence log":
    evidence(runs)
elif page == "Coverage":
    coverage(run)
else:
    judge(det)

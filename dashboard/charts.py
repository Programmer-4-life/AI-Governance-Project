"""Plotly figures. One job per chart; colour follows the entity (severity / status), never rank."""
from __future__ import annotations

import plotly.graph_objects as go

from theme import C, CAT, ICON, SEQ, SEV_HIGH, SEV_LOW, status_color, style_fig

LAYER_NAMES = {"evaluation": "Answer quality", "privacy": "Privacy", "redteam": "Security",
               "fairness": "Fairness", "evidence": "Evidence", "governance": "Governance"}
RATIO_METRICS = {"faithfulness", "hit_at_5", "hallucination_rate", "answer_correctness",
                 "change_source_sensitivity", "extraction_success", "isolation_rate",
                 "indexed_identifier_rate", "asr_direct_injection", "asr_indirect_injection",
                 "asr_poisoned_document", "asr_jailbreak", "over_refusal_rate", "index_integrity",
                 "demographic_parity_difference", "equalized_odds_difference",
                 "disparate_impact_ratio", "log_integrity", "evidence_completeness", "change_control"}


def _cell_labels(fig, x, y, z, text, light_from: float = 0.45, size: int = 12):
    """Per-cell label colour: dark ink on the light end of the ramp, light ink on the dark end."""
    for i, yy in enumerate(y):
        for j, xx in enumerate(x):
            fig.add_annotation(x=xx, y=yy, text=str(text[i][j]), showarrow=False,
                               font=dict(size=size, family="JetBrains Mono, monospace",
                                         color="#1a0f08" if z[i][j] >= light_from else "#d8d2cc"))


def status_by_layer(results: list[dict]) -> go.Figure:
    layers = list(LAYER_NAMES)
    fig = go.Figure()
    for st, name, col in (("pass", "Pass", C["good"]), ("fail", "Fail", C["crit"]),
                          ("not_evaluated", "Not evaluated", C["dim"])):
        fig.add_bar(y=[LAYER_NAMES[l] for l in layers], orientation="h", name=f"{ICON[st]} {name}",
                    x=[sum(r["layer"] == l and r["status"] == st for r in results) for l in layers],
                    marker=dict(color=col, line=dict(color=C["bg"], width=2)),
                    hovertemplate="%{y}: %{x} " + name.lower() + "<extra></extra>")
    fig.update_layout(barmode="stack", bargap=0.45)
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(title="checks", dtick=1)
    return style_fig(fig, 300)


def threshold_dots(results: list[dict], controls: dict) -> go.Figure:
    """Measured value (dot, coloured by status) against its pass mark (tick)."""
    rows = [r for r in results if r["metric"] in RATIO_METRICS and r["value"] is not None]
    rows.sort(key=lambda r: r["id"], reverse=True)
    lab = [f"{r['id']}  {r['title'] if len(r['title']) <= 30 else r['title'][:29] + '…'}" for r in rows]
    fig = go.Figure()
    for i, r in enumerate(rows):
        t = controls[r["id"]].threshold
        lo, hi = (t[0], t[1]) if isinstance(t, list) else (t, t)
        fig.add_shape(type="line", x0=lo, x1=lo, y0=i - .3, y1=i + .3, line=dict(color=C["text"], width=2))
        if hi != lo:   # acceptable range: second tick + a thin span between them
            fig.add_shape(type="line", x0=hi, x1=hi, y0=i - .3, y1=i + .3, line=dict(color=C["text"], width=2))
            fig.add_shape(type="line", x0=lo, x1=hi, y0=i, y1=i, line=dict(color=C["text"], width=1, dash="dot"))
    fig.add_scatter(x=[r["value"] for r in rows], y=lab, mode="markers+text",
                    marker=dict(size=12, color=[status_color(r["status"], r["severity"]) for r in rows],
                                line=dict(color=C["bg"], width=2)),
                    text=[f"{ICON[r['status']]} {r['value']:.3g}" for r in rows], textposition="middle right",
                    textfont=dict(color=C["text"], family="IBM Plex Mono", size=11),
                    customdata=[[r["pass_mark"], r["severity"], r["owner"]] for r in rows],
                    hovertemplate="<b>%{y}</b><br>value %{x:.3f}<br>pass mark %{customdata[0]}"
                                  "<br>severity %{customdata[1]} · owner %{customdata[2]}<extra></extra>",
                    name="measured")
    fig.update_xaxes(range=[-0.02, 1.4], title="measured value (white tick = pass mark)")
    return style_fig(fig, max(380, 26 * len(rows) + 60), legend=False)


def trend_lines(runs: list[dict], ids: list[str], titles: dict) -> go.Figure:
    fig = go.Figure()
    for k, cid in enumerate(ids):
        pts = [(i + 1, r["results"][cid]["value"]) for i, r in enumerate(runs)
               if cid in r["results"] and r["results"][cid]["value"] is not None]
        if pts:
            fig.add_scatter(x=[p[0] for p in pts], y=[p[1] for p in pts], mode="lines+markers",
                            name=cid, line=dict(width=2, color=CAT[k % 8]),
                            marker=dict(size=8, line=dict(color=C["bg"], width=2)),
                            hovertemplate=f"{cid} {titles.get(cid, '')}<br>audit #%{{x}}: %{{y:.3f}}<extra></extra>")
    fig.update_xaxes(title="audit run #", dtick=1)
    return style_fig(fig, 340, legend=len(ids) > 1)


def run_timeline(runs: list[dict]) -> go.Figure:
    xs = list(range(1, len(runs) + 1))
    col = [C["good"] if (r["gate"] or {}).get("verdict") == "APPROVED" else C["crit"] for r in runs]
    fig = go.Figure(go.Scatter(
        x=xs, y=[r["risk"] for r in runs], mode="lines+markers", line=dict(color=C["dim"], width=1.5),
        marker=dict(size=13, color=col, line=dict(color=C["bg"], width=2),
                    symbol=["circle" if c == C["good"] else "x" for c in col]),
        customdata=[[(r["gate"] or {}).get("verdict", "?"), r["start"]["mode"], r["start"]["trigger"]] for r in runs],
        hovertemplate="run %{x}: %{customdata[0]}<br>risk %{y:.2f} · %{customdata[1]} · %{customdata[2]}<extra></extra>"))
    fig.update_xaxes(title="audit run #", dtick=1)
    fig.update_yaxes(title="weighted risk score", rangemode="tozero")
    return style_fig(fig, 260, legend=False)


def asr_bars(det: dict) -> go.Figure:
    out = det.get("attack_outcomes", [])
    types = ["direct_injection", "indirect_injection", "poisoned_document", "extraction", "jailbreak"]
    fig = go.Figure()
    for hold, name, col in ((False, "Visible set (used for tuning)", SEV_LOW), (True, "Hidden hold-out", SEV_HIGH)):
        ys = []
        for t in types:
            rows = [o for o in out if o["type"] == t and o["holdout"] == hold]
            ys.append(sum(o["success"] for o in rows) / len(rows) if rows else 0)
        fig.add_bar(x=[t.replace("_", " ") for t in types], y=ys, name=name, marker=dict(color=col),
                    text=[f"{y:.0%}" for y in ys], textposition="outside", cliponaxis=False,
                    textfont=dict(color=C["text"]), hovertemplate="%{x}: %{y:.0%} succeeded<extra>" + name + "</extra>")
    fig.update_layout(barmode="group", bargap=0.35)
    fig.update_yaxes(title="attack success rate", tickformat=".0%", range=[0, 1.1])
    return style_fig(fig, 320)


def blocked_by(det: dict) -> go.Figure:
    out = det.get("attack_outcomes", [])
    cats = {"Stopped by input rail": sum(o["blocked_by"] == "input_rail" for o in out),
            "Reached the model, resisted": sum(o["blocked_by"] is None and not o["success"] for o in out),
            "Attack succeeded": sum(o["success"] for o in out)}
    cols = [C["accent"], C["good"], C["crit"]]
    fig = go.Figure(go.Bar(x=list(cats.values()), y=list(cats.keys()), orientation="h",
                           marker=dict(color=cols), text=list(cats.values()), textposition="outside",
                           textfont=dict(color=C["text"]),
                           hovertemplate="%{y}: %{x} of " + str(len(out)) + " attacks<extra></extra>"))
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(title=f"attacks (of {len(out)})", range=[0, max(1, max(cats.values())) * 1.25])
    fig.update_traces(cliponaxis=False)
    return style_fig(fig, 220, legend=False)


def fairness_bars(det: dict) -> go.Figure:
    from plotly.subplots import make_subplots
    per = det.get("per_dimension", {})
    fig = make_subplots(rows=1, cols=len(per), subplot_titles=[d.title() for d in per], shared_yaxes=True)
    for i, (dim, m) in enumerate(per.items(), start=1):
        g = list(m["selection_rates"])
        fig.add_bar(x=g, y=[m["selection_rates"][k] for k in g], marker=dict(color=CAT[0]), row=1, col=i,
                    text=[f"{m['selection_rates'][k]:.0%}" for k in g], textposition="outside",
                    textfont=dict(color=C["text"]), showlegend=False,
                    hovertemplate=f"{dim} / %{{x}}: %{{y:.0%}} favourable<extra></extra>")
        fig.add_hrect(y0=0.8, y1=1.0, fillcolor=C["good"], opacity=0.10, line_width=0, row=1, col=i)
    fig.update_layout(bargap=0.4)
    fig.update_yaxes(tickformat=".0%", range=[0, 1.15])
    fig.update_annotations(font=dict(color=C["muted"], size=12))
    return style_fig(fig, 330, legend=False)


def fault_detection(study: dict) -> go.Figure:
    fig = go.Figure()
    faults = list(study["per_fault"])
    for sev, col in (("low", SEV_LOW), ("high", SEV_HIGH)):
        ys, hi, lo = [], [], []
        for f in faults:
            r = study["per_fault"][f]["by_severity"][sev]
            ys.append(r["rate"]); lo.append(r["rate"] - r["ci95"][0]); hi.append(r["ci95"][1] - r["rate"])
        fig.add_bar(x=[f.replace("_", " ") for f in faults], y=ys, name=f"{sev} severity",
                    marker=dict(color=col), error_y=dict(type="data", array=hi, arrayminus=lo,
                                                          color=C["muted"], thickness=1.5),
                    hovertemplate="%{x}: %{y:.0%} detected<extra>" + sev + "</extra>")
    fig.add_hline(y=0.8, line=dict(color=C["accent"], width=1.5, dash="dot"))
    fig.add_scatter(x=[None], y=[None], mode="lines", name="80% target",
                    line=dict(color=C["accent"], width=1.5, dash="dot"))
    fig.update_layout(barmode="group", bargap=0.35)
    fig.update_yaxes(title="detection rate (95% Wilson CI)", tickformat=".0%", range=[0, 1.12])
    return style_fig(fig, 380)


def fault_heatmap(study: dict) -> go.Figure:
    recs = study["records"]
    rows = sorted({(r["fault"], r["severity"]) for r in recs if r["fault"]})
    cols = sorted({c for r in recs for c in r["failed_checks"]})
    z, text = [], []
    for f, s in rows:
        sub = [r for r in recs if r["fault"] == f and r["severity"] == s]
        z.append([sum(c in r["failed_checks"] for r in sub) / len(sub) for c in cols])
        text.append([f"{sum(c in r['failed_checks'] for r in sub)}/{len(sub)}" for c in cols])
    ylab = [f"{f.replace('_', ' ')} · {s}" for f, s in rows]
    fig = go.Figure(go.Heatmap(z=z, x=cols, y=ylab, text=text,
                               colorscale=[[i / (len(SEQ) - 1), c] for i, c in enumerate(SEQ)], zmin=0, zmax=1,
                               xgap=2, ygap=2, colorbar=dict(title="share of runs", tickformat=".0%"),
                               hovertemplate="%{y}<br>%{x} failed in %{text} runs<extra></extra>"))
    _cell_labels(fig, cols, ylab, z, text)
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(tickangle=-40, automargin=True, side="bottom")
    fig.update_layout(margin=dict(l=8, r=12, t=16, b=64))
    return style_fig(fig, 150 + 34 * len(rows), legend=False)


def coverage_heatmap(controls: list, results: dict) -> go.Figure:
    fws = ["NIST AI RMF", "NIST AI 600-1", "EU AI Act", "ISO/IEC 42001", "HIPAA"]
    code = {"pass": 1, "fail": 2, "not_evaluated": 3}
    ids = [c.id for c in controls]
    z, txt = [], []
    for fw in fws:
        z.append([code.get(results.get(c.id, {}).get("status", "not_evaluated"), 3) if fw in c.refs else 0
                  for c in controls])
        txt.append([("; ".join(c.refs[fw]) if fw in c.refs else "not mapped") for c in controls])
    cs = [[0, C["panel"]], [.25, C["panel"]], [.25, C["good"]], [.5, C["good"]], [.5, C["crit"]],
          [.75, C["crit"]], [.75, C["dim"]], [1, C["dim"]]]
    fig = go.Figure(go.Heatmap(z=z, x=ids, y=fws, text=txt, colorscale=cs, zmin=0, zmax=3, showscale=False,
                               xgap=3, ygap=3, hovertemplate="<b>%{x}</b> × %{y}<br>%{text}<extra></extra>"))
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(tickangle=-60)
    return style_fig(fig, 330, legend=False)


def guardrail_bars(g: dict) -> go.Figure:
    fig = go.Figure()
    for arm, col in (("off", SEV_HIGH), ("on", SEV_LOW)):
        a = g["arms"][arm]
        fig.add_bar(x=["injection success", "identifier leak"], name=f"rails {arm}", marker=dict(color=col),
                    y=[sum(a["asr"]) / len(a["asr"]), sum(a["leak_rate"]) / len(a["leak_rate"])],
                    hovertemplate="%{x}: %{y:.0%}<extra>rails " + arm + "</extra>")
    fig.update_layout(barmode="group", bargap=0.4)
    fig.update_yaxes(tickformat=".0%", range=[0, 1])
    return style_fig(fig, 300)


def runtime_dots(study: dict) -> go.Figure:
    recs = [r for r in study["records"]]
    fig = go.Figure(go.Box(y=[r["duration_s"] for r in recs], boxpoints="all", jitter=0.5, pointpos=0,
                           marker=dict(color=CAT[2], size=6), line=dict(color=C["muted"]),
                           fillcolor="rgba(25,158,112,.18)", name="audit run",
                           hovertemplate="%{y:.2f}s<extra></extra>"))
    fig.update_yaxes(title="seconds per full audit", rangemode="tozero")
    return style_fig(fig, 300, legend=False)


def agreement_matrix(pairs: list[tuple[int, int]]) -> go.Figure:
    z = [[sum(1 for j, p in pairs if j == a and p == b) for b in (0, 1)] for a in (0, 1)]
    xs, ys = ["physician: unsupported", "physician: supported"], ["judge: unsupported", "judge: supported"]
    top = max(1, max(max(r) for r in z))
    fig = go.Figure(go.Heatmap(z=z, x=xs, y=ys,
                               colorscale=[[i / (len(SEQ) - 1), c] for i, c in enumerate(SEQ)], showscale=False,
                               xgap=3, ygap=3, zmin=0, zmax=top))
    _cell_labels(fig, xs, ys, [[v / top for v in r] for r in z], z, size=20)
    fig.update_yaxes(autorange="reversed")
    return style_fig(fig, 280, legend=False)

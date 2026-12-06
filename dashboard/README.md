# CCARF dashboard — node-editor canvas

```bash
pip install streamlit plotly pandas        # in addition to requirements.txt
streamlit run dashboard/app.py             # http://localhost:8501
```

Reads `results/` live (the evidence log is the source of truth) and can run audits itself from the sidebar.

| View | What it shows |
|---|---|
| Overview | Release verdict, node-graph of the audit pipeline, KPI tiles, per-check "pulse" strip, status by risk area, release history |
| Checks | Every metric as a dot against its pass-mark tick; filterable table |
| Trends | Metric lines across audits, audit log |
| Red-team & privacy | Attack success by class (visible vs hidden hold-out), where attacks ended, leaks, guardrails off/on |
| Fairness | Favourable-answer rate by group, parity / impact ratio |
| Fault study | Detection rate per fault with 95% CIs, fault×check heatmap, run-time spread; can re-run the study |
| Evidence log | Live chain verification, hash-link view, the 5 tamper tests, entry table |
| Coverage | Framework × check heatmap, rule-to-check table |
| Judge vs physician | Kappa / agreement matrix once labels exist; blind labelling-sheet download |

Files: `app.py` (pages), `charts.py` (Plotly figures), `loaders.py` (reads results), `theme.py` (CSS + palette),
`.streamlit/config.toml` (native theme). Near-black graphite canvas with a dot grid, bordered node cards with port dots, white pill buttons,
pastel tag chips and a connected pipeline graph. The chart palette (no blue) was re-validated against the
card surface; status colours always carry an icon + label.

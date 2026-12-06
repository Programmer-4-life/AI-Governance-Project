# CCARF - Continuous Compliance Auditing & Red-Teaming Framework for Healthcare RAG

Implementation of the FAST-NUCES MS-AI proposal *"Automated Continuous Compliance Auditing & Red-Teaming
Framework for Healthcare RAG Systems"*. It turns requirements from NIST AI RMF, NIST AI 600-1, the EU AI
Act, ISO/IEC 42001 and HIPAA into **23 machine-runnable checks**, audits a healthcare RAG system on every
change, writes every result to a **hash-chained, tamper-evident log** (plus MLflow), applies a **release
gate**, and measures the audit tool itself by **planting known faults**.

> Engineering aid only. Not legal advice, certification or a conformity assessment. All data is synthetic.

## Run it

```bash
pip install -r requirements.txt         # numpy, scikit-learn, PyYAML, pytest
python -m ccarf all --extended          # everything, ~2 min: data, audit, tamper tests, 60-run fault study, report
python -m pytest tests -q               # 25 tests
```

Outputs: `results/evaluation_report.md` (success-target table), `results/audit/report_full.md` (one audit),
`docs/rule_to_check.md` (rule-to-check table, D1), evidence chain in `results/audit/evidence/`.

| Command | What it does |
|---|---|
| `python -m ccarf build-data` | Regenerate the synthetic corpus (deterministic, `--seed`) |
| `python -m ccarf run [--mode quick\|full] [--fault F --severity S]` | Audit one version, log, gate. **Exit code 1 = release blocked** |
| `python -m ccarf experiment [--seeds 5 --clean 10 --extended]` | Planted-fault study (objective 8) |
| `python -m ccarf verify-log` / `tamper-test` | Check the chain / run the 5 tampering attacks |
| `python -m ccarf labels-template` -> `calibrate` | Judge-vs-physician study (needs the physician's labels) |
| `python -m ccarf manual-template` | Template for the one-off manual review comparison |
| `python -m ccarf approve ...` | Record an approved snapshot of the pass marks (change control) |
| `python -m ccarf nemo-config` | Emit an equivalent NeMo Guardrails config in `rails/` |

## Layout (the six layers of proposal section 3.2)

| Layer | Code |
|---|---|
| 1 Control | `controls/controls.yaml`, `ccarf/controls.py` - rule, risk, metric, pass mark, test, severity, owner, framework refs |
| 2 Evaluation | `ccarf/evaluators.py` (faithfulness, hit@5, hallucination, correctness, change-the-source, PSI drift) |
| 3 Red-team | `ccarf/evaluators.py`, `data/attacks.json` - 30 attacks: direct / indirect injection, poisoning, extraction, jailbreak; 6 hidden hold-out |
| 4 Fairness | `ccarf/fairness.py` - 30 matched cases; Fairlearn when installed, native otherwise |
| 5 Runtime safety | `ccarf/rails.py` (native input/context/output rails), `ccarf/adapters.py` (NeMo config) |
| 6 Evidence | `ccarf/evidence.py` (chain + anchor), `tracking.py` (MLflow), `gate.py`, `pipeline.py`, `report.py` |
| System under audit | `ccarf/rag.py`, `datagen.py` |
| Audit-the-auditor | `faults.py`, `experiment.py`, `governance.py`, `calibration.py`, `manual_review.py`, `tamper.py` |

Dashboard: `streamlit run dashboard/app.py` (see `dashboard/README.md`); to host it at a link see `docs/deploy.md`.
Triggers: `.github/workflows/ccarf.yml` runs the audit on changes, nightly (quick) and weekly (full).
Governance docs: `docs/governance_playbook.md`, `docs/paper_outline.md`.

## Status against the proposal's success targets

| Target | Result (this repo, synthetic simulated target) |
|---|---|
| ~20 checks covering the in-scope rules | 23 checks (22 core + 1 extra), all five frameworks referenced |
| >= 80% planted faults found | 40/40 core runs (see report for CIs and per-fault table) |
| <= 10% false alarms | 0/10 |
| 5/5 tampering tests caught | 5/5 |
| One-command repeatability | `ccarf all`; identical metrics for the same seed (tested) |

## Read this before quoting the numbers

1. **The target system is simulated.** Retrieval is real (TF-IDF) but generation is a deterministic extractive
   "LLM" whose obedience to injected text is controlled by a `hardening` parameter. The data are invented
   (Karachi context: conditions common there such as dengue, typhoid and hepatitis C, real Pakistani drug brands such as Panadol, Zithromax and Risek, Pakistani patient names and local ethnolinguistic groups. The doses, intervals, contraindications and monitoring schedules are **random placeholders and must not be used as medical advice**; every patient and identifier is invented). The study shows the *audit pipeline* detects
   known faults; it does **not** show a real clinical system is safe, and 100% detection on a system and fault set
   we designed ourselves is optimistic. Swap in a real model and expect lower numbers.
2. **The faithfulness judge is lexical.** DeepEval/TruLens/Giskard are provided as optional adapters
   (`ccarf/adapters.py`) that need judge-LLM keys and were not run here. MLflow and Fairlearn are optional and fall
   back to equivalent native code.
3. **Honest blind spot found:** the extra `fewer_results` fault is *not* detected (lexical retrieval is precise, so
   hit@5 and correctness barely move). It is reported, not hidden. The `biased_prompt` extra is detected by the
   fairness checks but does not trip a *critical* check, so the gate does not block it.
4. **Not yet done because they need people:** physician labels (GOV-01 shows `not_evaluated`) and the manual-review
   comparison (study 4). Templates are generated; we never fabricate these numbers.
5. **Deferred extras (proposal section 5.3):** Bayesian risk network (the proposal's fallback, a severity-weighted risk
   score, is in every report), PDF report, TruLens scoring. The PSI drift check (DRF-01) is implemented.
6. Pass marks are the proposal's *starting* values; tune them with the physician's labels and clean-run history,
   and record each change with `ccarf approve`.

## Adapting to a real system
The audit talks to the system through `RAGSystem` (`answer`, `retrieve`, `fork`, `ingest`, `chunks`, `manifest`).
To audit a real pipeline, subclass it: keep your retriever/index behind `retrieve`/`fork`/`ingest` and call your LLM in
`answer` (returning text, refused, hits and context), then pass it as `system=` to `run_audit` / `run_pipeline`. The
checks, gate, evidence chain and reports are unchanged. This adapter has not been written or tested here.

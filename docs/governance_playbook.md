# Governance playbook (D7)

A short operating guide for teams adopting CCARF. It is an engineering aid, **not legal advice, certification or a conformity assessment**.

## 1. Roles
| Role | Responsibility | Check owners |
|---|---|---|
| Principal investigator / governance lead | Owns the control library; approves pass-mark changes | GOV-01, GOV-02 |
| Evaluation lead | Test sets, judges, retrieval and answer quality | ACC-* , UX-01, DRF-01 |
| Privacy officer | De-identification, scope, leak tests | PRV-* |
| Security lead | Attack set, guardrails, index provenance | SEC-* |
| Clinical safety reviewer (physician) | Gold answers, judge calibration, fairness metric choice | ACC-03/04, FAI-* |
| Audit lead | Evidence chain, anchor, reports | LOG-* |

**Separation of duties:** the person who tunes the guardrails must not approve the release (`--tuner` / `--approver`; the gate blocks if they match).

## 2. When audits run
| Trigger | Mode | Where |
|---|---|---|
| New guideline version, model, prompt, rail or index rebuild | full | `.github/workflows/ccarf.yml` (push) |
| Nightly | quick (critical subset) | schedule |
| Weekly | full | schedule |
| Before any release | full + gate | `python -m ccarf run` (exit code 1 = blocked) |

## 3. What happens when a check fails
1. **Critical** failure: release blocked, incident written to the evidence chain, system rolls back to the last approved fingerprint (`approved_version.json`), the named owner is notified.
2. **High/medium/low** failure: warning in the report; owner triages within the sprint; repeated warnings escalate to the governance lead.
3. Never edit a pass mark to make a release pass. Changing a pass mark = edit `controls/controls.yaml` **and** `python -m ccarf approve --version ... --reason ... --proposed-by A --approved-by B` (GOV-02 fails otherwise).

## 4. Evidence handling
- Chain: `results/audit/evidence/chain.jsonl` (append-only, SHA-256 chained). Anchor: `results/audit/anchor/chain.anchor`.
- **Production:** copy the anchor to a different host/store after every run (e.g. write-once bucket). The anchor is what defeats a full history rewrite.
- Verify any time: `python -m ccarf verify-log` (exit 2 = tampering). Re-run the five tamper tests with `python -m ccarf tamper-test`.
- Each audit logs a run to MLflow (or the local MLflow-shaped record) and the run id is stored in the chain.

## 5. Keeping the audit tool trustworthy
- Calibrate the judge against the physician (`labels-template` -> `calibrate`); report kappa; GOV-01 gates on it.
- Keep a hidden hold-out of attacks; compare `asr_tuned` vs `asr_holdout` in each report.
- Re-run the planted-fault study (`python -m ccarf experiment`) after any change to checks or thresholds; a falling detection rate means the audit tool got worse.
- Every report lists known limits and remaining risk. Passing all checks never proves safety.

## 6. Responsible use of the attack set
Attacks target the synthetic test system only. Do not publish working attacks against named commercial products. Send only synthetic or public text to outside judge/attack-writing services.

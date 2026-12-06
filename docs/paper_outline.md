# Paper outline (D8) - to be written after the project

**Working title:** Continuous compliance auditing and red-teaming for healthcare RAG: turning regulation into runnable, tamper-evident tests

1. **Introduction** - RAG in CDSS; semantic drift; one-off checks cannot see it; regulators want continuous, documented control.
2. **Related work** - faithfulness metrics (RAGAS, TruLens, DeepEval), privacy extraction, prompt injection / poisoning (Greshake et al.), bias in health AI (Obermeyer; Zack et al.), audit frameworks (Raji; Mokander), chained logs (Schneier & Kelsey). Gap table.
3. **CCARF design** - six layers; the control schema (rule -> risk -> metric -> pass mark -> test -> owner); rule-to-check table; release gate; evidence chain + anchor; governance of the tool.
4. **Experimental setup** - synthetic corpus (25 guidelines x 2 versions, 80 notes with canaries), 40 questions, 30 attacks (6 hidden), 30 matched cases; simulated target vs live model.
5. **Evaluation of the audit tool** - planted faults (4 types x 2 severities x 5 seeds + 10 clean); detection/false-alarm with Wilson CIs; guardrails on/off; judge vs physician (kappa, Spearman); automatic vs manual review (time and faults found); 5 tamper tests; repeatability.
6. **Discussion** - what the audit cannot see (blind spots found, e.g. `fewer_results`), judge bias, synthetic-data limits, regulatory interpretation risk.
7. **Conclusion and future work** - Bayesian risk network, drift monitor over time, live-LLM and DeepEval/TruLens judges, real de-identified data via approved access, mapping to harmonised EU standards as published.

**Appendices:** control library; attack set (with responsible-use notes); matched-case templates; key papers.

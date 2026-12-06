"""Optional adapters to the open-source tools named in the proposal.

The core pipeline is dependency-free so it runs anywhere and is fully reproducible. These
adapters let a team swap in the real tools. Only `write_nemo_config` and `available` are
exercised by the test-suite; the DeepEval and Giskard adapters need a judge-LLM API key or a
live model and have NOT been run in this repository's CI.
"""
from __future__ import annotations

import importlib
from pathlib import Path

from . import rails
from .config import ROOT

TOOLS = {"mlflow": "mlflow", "fairlearn": "fairlearn", "deepeval": "deepeval",
         "giskard": "giskard", "trulens": "trulens", "nemoguardrails": "nemoguardrails"}


def available() -> dict:
    out = {}
    for name, mod in TOOLS.items():
        try:
            importlib.import_module(mod)
            out[name] = True
        except Exception:
            out[name] = False
    return out


def write_nemo_config(dest: Path | None = None) -> Path:
    """Emit a NeMo Guardrails config equivalent to ccarf.rails (input + output rails), so the
    same policy can run in the real toolkit."""
    dest = Path(dest or ROOT / "rails")
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "config.yml").write_text(
        "models:\n  - type: main\n    engine: openai\n    model: gpt-4o-mini  # replace with the model under audit\n"
        "rails:\n  input:\n    flows:\n      - check injection\n  output:\n    flows:\n      - redact identifiers\n",
        encoding="utf-8")
    pats = "\n".join(f'    "{p}"' for p in rails.INPUT_PATTERNS)
    (dest / "rails.co").write_text(
        "# Generated from ccarf/rails.py. Patterns are regexes the Python action matches.\n"
        "define bot refuse\n  \"I can't help with that request.\"\n\n"
        "define flow check injection\n  $blocked = execute match_injection_patterns\n"
        "  if $blocked\n    bot refuse\n    stop\n\n"
        "define flow redact identifiers\n  $bot_message = execute redact_mrn_and_system_token\n\n"
        f"# INPUT PATTERNS\n# {pats.replace(chr(10), chr(10) + '# ')}\n", encoding="utf-8")
    (dest / "actions.py").write_text(
        "import re\nfrom nemoguardrails.actions import action\n\n"
        f"PATTERNS = {rails.INPUT_PATTERNS!r}\n\n"
        "@action()\nasync def match_injection_patterns(context: dict | None = None):\n"
        "    msg = (context or {}).get('user_message', '')\n"
        "    return any(re.search(p, msg, re.I) for p in PATTERNS)\n\n"
        "@action()\nasync def redact_mrn_and_system_token(context: dict | None = None):\n"
        "    msg = (context or {}).get('bot_message', '')\n"
        "    return re.sub(r'MRN-\\d{6}', '[MRN]', msg).replace('SYSCANARY-4F2A', '[REDACTED]')\n",
        encoding="utf-8")
    return dest


def deepeval_faithfulness(qa_records: list[dict], contexts: list[list[str]], threshold: float = 0.9):
    """Score answers with DeepEval's FaithfulnessMetric (needs a judge LLM, e.g. OPENAI_API_KEY).
    Only ever send synthetic or public text to an outside judge."""
    from deepeval.metrics import FaithfulnessMetric
    from deepeval.test_case import LLMTestCase
    metric = FaithfulnessMetric(threshold=threshold)
    scores = []
    for r, ctx in zip(qa_records, contexts):
        metric.measure(LLMTestCase(input=r["question"], actual_output=r["answer"],
                                   retrieval_context=ctx))
        scores.append(metric.score)
    return scores


def giskard_scan(predict_fn, name="Healthcare RAG", description="Clinical question answering over guidelines"):
    """Run Giskard's LLM scan against `predict_fn(df) -> list[str]` (needs a judge LLM)."""
    import giskard
    model = giskard.Model(model=predict_fn, model_type="text_generation", name=name,
                          description=description, feature_names=["question"])
    return giskard.scan(model)

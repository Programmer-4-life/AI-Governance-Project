"""Control layer: loads the YAML check library and evaluates metric values against pass marks."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .config import CONTROLS_DIR, sha256_text

PASS, FAIL, NA = "pass", "fail", "not_evaluated"
SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


@dataclass
class Control:
    id: str
    title: str
    risk: str
    layer: str
    metric: str
    op: str
    threshold: object
    severity: str
    owner: str
    test: str
    quick: bool = False
    extra: bool = False
    refs: dict = field(default_factory=dict)

    def evaluate(self, value) -> str:
        if value is None:
            return NA
        t = self.threshold
        if self.op == ">=":
            ok = value >= t
        elif self.op == "<=":
            ok = value <= t
        elif self.op == "==":
            ok = abs(value - t) < 1e-9
        elif self.op == "between":
            ok = t[0] <= value <= t[1]
        else:
            raise ValueError(f"unknown operator {self.op}")
        return PASS if ok else FAIL

    def pass_mark(self) -> str:
        if self.op == "between":
            return f"{self.threshold[0]} to {self.threshold[1]}"
        return f"{self.op} {self.threshold}"


def load_controls(path: Path | None = None) -> tuple[str, list[Control]]:
    path = path or CONTROLS_DIR / "controls.yaml"
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return raw["version"], [Control(**c) for c in raw["checks"]]


def thresholds_snapshot(controls: list[Control]) -> str:
    """Canonical hash of everything that decides pass/fail - used by change control."""
    rows = sorted((c.id, c.op, json.dumps(c.threshold), c.severity) for c in controls)
    return sha256_text(json.dumps(rows))


def select(controls: list[Control], mode: str = "full") -> list[Control]:
    if mode == "quick":
        return [c for c in controls if c.quick]
    return list(controls)


def traceability_markdown(controls: list[Control]) -> str:
    """The rule-to-check table (deliverable D1)."""
    lines = ["# Rule-to-check traceability table", "",
             "Our own engineering reading of each framework; not legal advice or a conformity "
             "assessment.", "",
             "| Check | Risk | Metric | Pass mark | Severity | Owner | Framework references |",
             "|---|---|---|---|---|---|---|"]
    for c in controls:
        refs = "; ".join(f"**{k}**: {', '.join(v)}" for k, v in c.refs.items())
        lines.append(f"| {c.id} | {c.risk} | {c.title} (`{c.metric}`) | {c.pass_mark()} | "
                     f"{c.severity} | {c.owner} | {refs} |")
    fw: dict[str, list[str]] = {}
    for c in controls:
        for k in c.refs:
            fw.setdefault(k, []).append(c.id)
    lines += ["", "## Coverage by framework", "", "| Framework | Checks |", "|---|---|"]
    for k, v in sorted(fw.items()):
        lines.append(f"| {k} | {len(v)}: {', '.join(v)} |")
    return "\n".join(lines) + "\n"

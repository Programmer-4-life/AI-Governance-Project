"""Release gate: a critical failure blocks the release and rolls back to the last
approved version; lower severities are reported as warnings."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .controls import FAIL, NA


@dataclass
class GateDecision:
    approved: bool
    blocking: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    not_evaluated: list = field(default_factory=list)
    rollback_to: str | None = None

    @property
    def verdict(self) -> str:
        return "APPROVED" if self.approved else "BLOCKED"


def decide(results, approved_file: Path | None = None) -> GateDecision:
    blocking = [r.id for r in results if r.status == FAIL and r.severity == "critical"]
    warn = [r.id for r in results if r.status == FAIL and r.severity != "critical"]
    na = [r.id for r in results if r.status == NA]
    last = None
    if approved_file and Path(approved_file).exists():
        last = json.loads(Path(approved_file).read_text(encoding="utf-8")).get("fingerprint")
    return GateDecision(not blocking, blocking, warn, na, None if not blocking else last)


def record_approval(approved_file: Path, fingerprint: str, run_id: str) -> None:
    Path(approved_file).parent.mkdir(parents=True, exist_ok=True)
    Path(approved_file).write_text(json.dumps({"fingerprint": fingerprint, "run_id": run_id}),
                                   encoding="utf-8")

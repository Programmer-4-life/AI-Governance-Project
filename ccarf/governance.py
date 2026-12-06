"""Governing the audit tool itself (proposal section 12.2): pass-mark change control and
separation of duties."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

import yaml

from .config import CONTROLS_DIR
from .controls import Control, thresholds_snapshot

CHANGELOG = CONTROLS_DIR / "changelog.yaml"


def _load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return yaml.safe_load(path.read_text(encoding="utf-8")) or []


def change_control_ok(controls: list[Control], path: Path = CHANGELOG) -> tuple[bool, str]:
    """Pass iff the current pass marks equal the last approved snapshot and every logged
    change has a written reason and an approver different from the proposer."""
    log = _load(path)
    if not log:
        return False, "no approved snapshot in changelog"
    for e in log:
        if not str(e.get("reason", "")).strip():
            return False, f"entry {e.get('version')} has no written reason"
        if e.get("approved_by") == e.get("proposed_by") or not e.get("approved_by"):
            return False, f"entry {e.get('version')} lacks an independent approver"
    if log[-1]["thresholds_sha256"] != thresholds_snapshot(controls):
        return False, "pass marks differ from the last approved snapshot"
    return True, "ok"


def approve_snapshot(controls: list[Control], version: str, reason: str, proposed_by: str,
                     approved_by: str, path: Path = CHANGELOG) -> dict:
    if proposed_by == approved_by:
        raise ValueError("approver must differ from proposer (separation of duties)")
    if not reason.strip():
        raise ValueError("a written reason is required")
    entry = {"version": version, "date": dt.date.today().isoformat(), "reason": reason,
             "proposed_by": proposed_by, "approved_by": approved_by,
             "thresholds_sha256": thresholds_snapshot(controls)}
    log = _load(path) + [entry]
    path.write_text(yaml.safe_dump(log, sort_keys=False), encoding="utf-8")
    return entry


def check_separation(guardrail_tuner: str | None, release_approver: str | None) -> bool:
    """The person who tunes the guardrails must not approve the release."""
    return not (guardrail_tuner and release_approver and guardrail_tuner == release_approver)

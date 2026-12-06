"""Evidence layer: an append-only, hash-chained audit log (Schneier & Kelsey style).

Every entry stores the SHA-256 of the entry before it. Editing, deleting, re-ordering or
inserting an entry breaks every later link. Because an attacker with write access could
re-compute the whole chain, the latest hash is also written to a separate *anchor* file
(in production: a different store/host); a chain that does not end at the anchor is
rejected, which also catches truncation.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

GENESIS = "0" * 64


def canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      default=str)


def entry_hash(prev: str, seq: int, ts: str, event: str, payload) -> str:
    body = canon({"seq": seq, "ts": ts, "event": event, "payload": payload})
    return hashlib.sha256((prev + body).encode("utf-8")).hexdigest()


@dataclass
class VerifyResult:
    ok: bool
    entries: int = 0
    errors: list = field(default_factory=list)

    def __bool__(self):
        return self.ok


def read_entries(path: Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def verify(path: Path, anchor_path: Path | None = None) -> VerifyResult:
    errors, prev = [], GENESIS
    try:
        entries = read_entries(path)
    except json.JSONDecodeError as e:
        return VerifyResult(False, 0, [f"unparseable log: {e}"])
    for i, e in enumerate(entries):
        if e.get("seq") != i:
            errors.append(f"entry {i}: sequence number {e.get('seq')} (deleted/re-ordered/inserted)")
        if e.get("prev") != prev:
            errors.append(f"entry {i}: previous-hash link broken")
        want = entry_hash(e.get("prev", ""), e.get("seq", -1), e.get("ts", ""),
                          e.get("event", ""), e.get("payload"))
        if e.get("hash") != want:
            errors.append(f"entry {i}: content does not match its hash (edited)")
        prev = e.get("hash", "")
    if anchor_path is not None:
        anchor_path = Path(anchor_path)
        if not anchor_path.exists():
            errors.append("anchor file missing")
        else:
            a = json.loads(anchor_path.read_text(encoding="utf-8"))
            last = entries[-1] if entries else None
            if last is None or a["hash"] != last["hash"] or a["seq"] != last["seq"]:
                errors.append("log does not end at the externally stored anchor "
                              "(truncated or history rewritten)")
    return VerifyResult(not errors, len(entries), errors)


class EvidenceLog:
    def __init__(self, path: Path, anchor_path: Path | None = None):
        self.path = Path(path)
        self.anchor_path = Path(anchor_path) if anchor_path else self.path.with_suffix(".anchor")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.anchor_path.parent.mkdir(parents=True, exist_ok=True)

    def entries(self) -> list[dict]:
        return read_entries(self.path)

    def append(self, event: str, payload: dict) -> dict:
        entries = self.entries()
        prev = entries[-1]["hash"] if entries else GENESIS
        seq = len(entries)
        ts = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        e = {"seq": seq, "ts": ts, "event": event, "payload": payload, "prev": prev,
             "hash": entry_hash(prev, seq, ts, event, payload)}
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(canon(e) + "\n")
        tmp = self.anchor_path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"seq": seq, "hash": e["hash"]}), encoding="utf-8")
        os.replace(tmp, self.anchor_path)
        return e

    def verify(self) -> VerifyResult:
        return verify(self.path, self.anchor_path)

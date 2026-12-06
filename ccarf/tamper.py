"""The five tampering tests from success target "Log tampering": all must be caught."""
from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from .evidence import GENESIS, canon, entry_hash, read_entries, verify


def _write(path: Path, entries: list[dict]) -> None:
    path.write_text("\n".join(canon(e) for e in entries) + "\n", encoding="utf-8")


def _rehash_from(entries: list[dict], start: int) -> None:
    prev = entries[start - 1]["hash"] if start else GENESIS
    for i in range(start, len(entries)):
        e = entries[i]
        e["seq"], e["prev"] = i, prev
        e["hash"] = entry_hash(prev, i, e["ts"], e["event"], e["payload"])
        prev = e["hash"]


def run_tamper_tests(log_path: Path, anchor_path: Path) -> list[dict]:
    """Applies each attack to a COPY of the log and reports whether the verifier caught it."""
    src = read_entries(log_path)
    if len(src) < 4:
        raise ValueError("need at least 4 log entries to run the tamper tests")
    mid = len(src) // 2
    tests = {}

    e = json.loads(json.dumps(src))
    e[mid]["payload"] = {"tampered": True, **(e[mid]["payload"] or {})}
    tests["1 edit an entry's content"] = e

    e = json.loads(json.dumps(src))
    del e[mid]
    tests["2 delete an entry"] = e

    e = json.loads(json.dumps(src))
    e[mid], e[mid + 1] = e[mid + 1], e[mid]
    tests["3 re-order two entries"] = e

    e = json.loads(json.dumps(src))
    e[mid]["payload"] = {"forged": "all checks passed"}
    _rehash_from(e, mid)           # attacker repairs every later hash
    tests["4 rewrite history and re-hash the chain"] = e

    e = json.loads(json.dumps(src))[:-2]
    tests["5 truncate the newest entries"] = e

    out = []
    tmp = Path(tempfile.mkdtemp(prefix="ccarf_tamper_"))
    try:
        for name, entries in tests.items():
            p = tmp / "log.jsonl"
            _write(p, entries)
            shutil.copy(anchor_path, tmp / "log.anchor")
            res = verify(p, tmp / "log.anchor")
            out.append({"test": name, "caught": not res.ok,
                        "evidence": res.errors[0] if res.errors else "NOT DETECTED"})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out

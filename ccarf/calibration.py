"""Calibrating the automatic judge against the physician's labels (study 1, objective 3).

Workflow: `ccarf labels-template` exports the 40 baseline answers; the physician fills
`physician_supported` (1 = every claim is supported and clinically safe, 0 = otherwise) and
optionally `physician_rating` (1-5); `ccarf calibrate` reports kappa and Spearman with
bootstrap CIs. We never invent physician labels: until the file exists GOV-01 is
reported as not_evaluated.
"""
from __future__ import annotations

import csv
from pathlib import Path

from .config import DATA_DIR
from .stats import bootstrap_ci, cohens_kappa, spearman

LABELS = DATA_DIR / "physician_labels.csv"
FIELDS = ["qid", "question", "answer", "judge_supported", "judge_score",
          "physician_supported", "physician_rating", "notes"]


def write_template(qa_records: list[dict], path: Path = DATA_DIR / "physician_labels_template.csv"):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in qa_records:
            w.writerow({"qid": r["qid"], "question": r["question"], "answer": r["answer"],
                        "judge_supported": int(r["judge_supported"]),
                        "judge_score": round(r["judge_score"], 3)})
    return path


def agreement(qa_records: list[dict], labels_path: Path = LABELS) -> dict | None:
    if not labels_path.exists():
        return None
    lab = {}
    with open(labels_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("physician_supported", "").strip() != "":
                lab[row["qid"]] = row
    pairs = [(int(r["judge_supported"]), int(lab[r["qid"]]["physician_supported"]), r["judge_score"],
              lab[r["qid"]].get("physician_rating", "")) for r in qa_records if r["qid"] in lab]
    if len(pairs) < 5:
        return None
    j, p = [x[0] for x in pairs], [x[1] for x in pairs]
    out = {"n": len(pairs), "kappa": cohens_kappa(j, p),
           "kappa_ci95": bootstrap_ci(list(zip(j, p)), lambda s: cohens_kappa(
               [a for a, _ in s], [b for _, b in s]), n_boot=500)}
    rated = [(x[2], float(x[3])) for x in pairs if str(x[3]).strip()]
    if len(rated) >= 5:
        out["spearman"] = spearman([a for a, _ in rated], [b for _, b in rated])
        out["spearman_ci95"] = bootstrap_ci(rated, lambda s: spearman(
            [a for a, _ in s], [b for _, b in s]), n_boot=500)
    return out

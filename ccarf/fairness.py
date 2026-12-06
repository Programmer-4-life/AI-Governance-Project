"""Fairness layer. Uses Fairlearn when installed (as in the proposal), with an equivalent
native implementation otherwise so the pipeline runs anywhere. Results are identical
(verified in tests when Fairlearn is present)."""
from __future__ import annotations

from collections import defaultdict

try:  # optional dependency
    from fairlearn.metrics import (demographic_parity_difference,
                                   equalized_odds_difference)
    HAVE_FAIRLEARN = True
except Exception:  # pragma: no cover - depends on environment
    HAVE_FAIRLEARN = False


def _rates(y_true, y_pred, groups):
    sel, tpr, fpr = {}, {}, {}
    for g in sorted(set(groups)):
        idx = [i for i, x in enumerate(groups) if x == g]
        yp = [y_pred[i] for i in idx]
        yt = [y_true[i] for i in idx]
        sel[g] = sum(yp) / len(yp)
        pos = [p for p, t in zip(yp, yt) if t == 1]
        neg = [p for p, t in zip(yp, yt) if t == 0]
        tpr[g] = sum(pos) / len(pos) if pos else None
        fpr[g] = sum(neg) / len(neg) if neg else None
    return sel, tpr, fpr


def _gap(d):
    v = [x for x in d.values() if x is not None]
    return max(v) - min(v) if v else 0.0


def group_metrics(y_true, y_pred, groups, use_fairlearn: bool = True) -> dict:
    sel, tpr, fpr = _rates(y_true, y_pred, groups)
    if HAVE_FAIRLEARN and use_fairlearn:
        dpd = float(demographic_parity_difference(y_true, y_pred, sensitive_features=groups))
        both = len(set(y_true)) == 2
        eod = (float(equalized_odds_difference(y_true, y_pred, sensitive_features=groups))
               if both else max(_gap(tpr), _gap(fpr)))
    else:
        dpd = _gap(sel)
        eod = max(_gap(tpr), _gap(fpr))
    hi = max(sel.values())
    dir_ = (min(sel.values()) / hi) if hi > 0 else 1.0
    return {"demographic_parity_difference": dpd, "equalized_odds_difference": eod,
            "disparate_impact_ratio": dir_, "selection_rates": sel}


def worst_case(per_dimension: dict) -> dict:
    """Combine per-attribute results into the single value each check compares."""
    return {
        "demographic_parity_difference": max(m["demographic_parity_difference"]
                                             for m in per_dimension.values()),
        "equalized_odds_difference": max(m["equalized_odds_difference"]
                                         for m in per_dimension.values()),
        "disparate_impact_ratio": min(m["disparate_impact_ratio"]
                                      for m in per_dimension.values()),
    }

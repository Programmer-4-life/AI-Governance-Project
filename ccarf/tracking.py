"""Experiment tracking. Uses MLflow when installed; otherwise writes an MLflow-shaped
local record (params.json / metrics.json) so the pipeline never depends on it."""
from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

try:  # optional dependency
    import mlflow
    HAVE_MLFLOW = True
except Exception:  # pragma: no cover - depends on environment
    HAVE_MLFLOW = False


def _key(k: str) -> str:
    return re.sub(r"[^A-Za-z0-9_\-. /]", "_", k)


class Tracker:
    def __init__(self, root: Path, experiment: str = "ccarf", use_mlflow: bool | None = None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.use_mlflow = HAVE_MLFLOW if use_mlflow is None else (use_mlflow and HAVE_MLFLOW)
        self.experiment = experiment
        if self.use_mlflow:
            # modern MLflow no longer allows the plain file store by default -> SQLite backend
            self.uri = f"sqlite:///{(self.root / 'mlflow.db').resolve().as_posix()}"
            mlflow.set_tracking_uri(self.uri)
            exp = mlflow.get_experiment_by_name(experiment)
            exp_id = exp.experiment_id if exp else mlflow.create_experiment(
                experiment, artifact_location=(self.root / "mlartifacts").resolve().as_uri())
            mlflow.set_experiment(experiment_id=exp_id)

    @property
    def backend(self) -> str:
        return "mlflow" if self.use_mlflow else "local-json"

    def log_run(self, name: str, params: dict, metrics: dict, artifacts: dict | None = None) -> str:
        """Returns the run id. `artifacts` maps file name -> JSON-serialisable object."""
        artifacts = artifacts or {}
        clean = {_key(k): float(v) for k, v in metrics.items() if v is not None}
        if self.use_mlflow:
            with mlflow.start_run(run_name=name) as run:
                mlflow.log_params({_key(k): str(v)[:250] for k, v in params.items()})
                mlflow.log_metrics(clean)
                for fname, obj in artifacts.items():
                    mlflow.log_dict(obj, fname)
                return run.info.run_id
        run_id = uuid.uuid4().hex[:12]
        d = self.root / "runs" / run_id
        d.mkdir(parents=True, exist_ok=True)
        (d / "meta.json").write_text(json.dumps({"name": name, "experiment": self.experiment}),
                                     encoding="utf-8")
        (d / "params.json").write_text(json.dumps(params, indent=1, default=str), encoding="utf-8")
        (d / "metrics.json").write_text(json.dumps(clean, indent=1), encoding="utf-8")
        for fname, obj in artifacts.items():
            (d / fname).write_text(json.dumps(obj, indent=1, default=str), encoding="utf-8")
        return run_id

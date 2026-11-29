"""
src/tracking.py — optional MLflow logging of training runs
===========================================================
train.py calls log_training() after evaluation. If mlflow is not installed it does
nothing, so MLflow stays an optional dependency.

    mlflow ui --backend-store-uri sqlite:///mlflow.db
"""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)
BASE_DIR = Path(__file__).resolve().parent.parent
EXPERIMENT = "FootballIQ-Training"


def log_training(report: dict, params: dict, artifacts: list[Path]) -> str:
    """Log params, test metrics and artefacts. Returns the run id, or '' when skipped."""
    try:
        import mlflow
    except ImportError:
        return ""
    try:
        mlflow.set_tracking_uri(f"sqlite:///{BASE_DIR / 'mlflow.db'}")
        mlflow.set_experiment(EXPERIMENT)
        with mlflow.start_run(run_name=f"train {report['trained_at'][:10]}") as run:
            mlflow.log_params({**params, "data_end": report["data_range"][1],
                               "n_test": report["split"]["test"]["n_with_odds"]})
            for model, scores in report["test_1x2"].items():
                key = "".join(c if c.isalnum() else "_" for c in model.lower()).strip("_")
                mlflow.log_metrics({f"{key}.{m}": v for m, v in scores.items() if m != "n"})
            mlflow.log_metrics({f"goals.{k}": v for k, v in report["test_goals"].items()})
            for path in artifacts:
                mlflow.log_artifact(str(path))
            return run.info.run_id
    except Exception as exc:  # tracking must never break training
        logger.warning(f"MLflow logging skipped: {exc}")
        return ""

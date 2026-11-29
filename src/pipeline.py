"""
src/pipeline.py — keep data, ratings and model current
=======================================================
    python -m src.pipeline            # fetch results; retrain + re-audit only if new matches arrived
    python -m src.pipeline --force    # retrain even without new matches

Run it on a schedule (the GitHub Actions workflow in .github/workflows/refresh.yml runs
it every 6 hours) and the model is retrained after every round of games. Ratings,
form and context in the app update from the new results even between retrains.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone

import pandas as pd

from src import data_audit, data_update

STATUS = data_update.BASE_DIR / "models" / "pipeline_status.json"


def model_data_end() -> pd.Timestamp | None:
    metrics = data_update.BASE_DIR / "models" / "metrics.json"
    if not metrics.exists():
        return None
    return pd.Timestamp(json.loads(metrics.read_text())["data_range"][1])


def run(force: bool = False) -> dict:
    data_update.main()  # writes Data/Matches_update.csv
    latest = data_update.load_all().MatchDate.max()
    trained = model_data_end()
    retrain = force or trained is None or latest > trained
    if retrain:
        import train  # heavy: xgboost, ~5 minutes
        train.main()
    data_audit.run()
    status = {"ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "latest_result": str(latest.date()),
              "model_trained_through": str((model_data_end() or latest).date()),
              "retrained": bool(retrain)}
    STATUS.write_text(json.dumps(status, indent=2))
    return status


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="retrain even without new results")
    print(json.dumps(run(ap.parse_args().force), indent=2))

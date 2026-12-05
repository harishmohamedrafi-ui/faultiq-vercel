#!/usr/bin/env python3
"""Run FAULTIQ ground-truth evaluation across all fault scenarios and print measured metrics."""
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base, SessionLocal, engine
from app.seed import seed_database
from app.services.reporting import run_ground_truth_evaluation


def main() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db)
        run = run_ground_truth_evaluation(db)
        summary = {
            "scenarios_tested": run.scenarios_tested,
            "mttd_avg_s": run.mttd_avg_s,
            "mtti_avg_s": run.mtti_avg_s,
            "mttr_avg_s": run.mttr_avg_s,
            "top1_accuracy": run.top1_accuracy,
            "top3_accuracy": run.top3_accuracy,
            "false_positive_rate": run.false_positive_rate,
            "false_action_rate": run.false_action_rate,
            "details": run.details_json,
        }
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

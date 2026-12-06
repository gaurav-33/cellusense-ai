"""Command line helpers.

    python -m app.cli seed [--points 4000] [--sites 8] [--name simulated-demo]

Creates a SIMULATED dataset, trains the four models on it and activates the best one, so the UI has
something to show immediately. Uses the same database/model directory as the API (CELLUSENSE_* env vars).
"""
from __future__ import annotations

import argparse
import sys
from types import SimpleNamespace

from app.config import Settings
from app.datasets.synthetic import SyntheticConfig, generate_synthetic_dataset
from app.db.models import Dataset
from app.main import create_app
from app.db.session import init_db
from app.services import datastore, jobs


def seed(args) -> int:
    app = create_app(Settings.from_env())
    init_db(app.state.engine)
    db = app.state.session_factory()
    try:
        if db.query(Dataset).filter(Dataset.name == args.name).first():
            print(f"dataset '{args.name}' already exists; choose another --name", file=sys.stderr)
            return 1
        cfg = SyntheticConfig(n_sites=args.sites, n_points=args.points, seed=args.seed)
        print(f"generating simulated dataset ({args.sites} sites, {args.points} points)...")
        stations, meas = generate_synthetic_dataset(cfg)
        ds = datastore.save_dataset(db, name=args.name, provenance="simulated", source=meas["source"].iloc[0],
                                    description="Synthetic propagation-based dataset: SIMULATED, not real network measurements.",
                                    measurements=meas, stations=stations, report=None, user_id=None)
        print(f"saved dataset #{ds.id}; training models (this can take a few minutes)...")
        job_id = app.state.jobs.create("training")
        req = SimpleNamespace(dataset_id=ds.id, algorithms=["linear_regression", "random_forest", "gradient_boosting", "xgboost"],
                              seed=args.seed, n_iter=args.n_iter, n_splits=5, include_coordinates=True)
        jobs._run_training(app, job_id, req, None)
        job = app.state.jobs.get(job_id)
        if job["status"] != "completed":
            print("training failed:", job["error"], file=sys.stderr)
            return 2
        r = job["result"]
        print(f"done: model {r['version']} ({r['selected_model']}), hold-out RMSE {r['test_metrics']['rmse']:.2f} dB "
              "(simulator fidelity, NOT real-network accuracy)")
        return 0
    finally:
        db.close()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("seed", help="create a simulated dataset and train models")
    s.add_argument("--name", default="simulated-demo")
    s.add_argument("--sites", type=int, default=8)
    s.add_argument("--points", type=int, default=4000)
    s.add_argument("--seed", type=int, default=42)
    s.add_argument("--n-iter", type=int, default=6)
    s.set_defaults(func=seed)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

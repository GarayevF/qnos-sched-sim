"""Run the experiments and write one CSV row per run.

    python scripts/experiments.py            # all three, 30 seeds each
    python scripts/experiments.py e2 --seeds 5

e1  baseline on Scenario A, with and without multitasking (validation)
e2  time-bin policies on Scenario A
e3  all policies on Scenario B: number of programs (with one and two CNPU
    workers), coherence time, CNPU jitter
"""

import argparse
import csv
from dataclasses import replace
from pathlib import Path

from qsched.config import SimConfig
from qsched.metrics import summarize
from qsched.run import simulate

T_COH_MS = 13.0  # the paper's value; the live budget is scaled with it (A9)
PROGRAM_COUNTS = [1, 2, 3, 4, 5]  # N of each kind, so 2N programs
N_FOR_SWEEPS = 3


def run(cfg: SimConfig, seeds: int, **programs) -> list[dict]:
    rows = []
    for seed in range(1, seeds + 1):
        log = simulate(replace(cfg, seed=seed), **programs)
        rows.append({"seed": seed, **summarize(log, cfg.live_budget_ms)})
    return rows


def e1(seeds: int) -> list[dict]:
    rows = []
    for n in PROGRAM_COUNTS:
        for multitasking in (True, False):
            for row in run(SimConfig(), seeds, n_local=n, n_client=n, multitasking=multitasking):
                rows.append({"scheduler": "baseline", "programs": 2 * n, "multitasking": multitasking, **row})
    return rows


def e2(seeds: int) -> list[dict]:
    rows = []
    for scheduler in ("baseline", "timebin_hold", "timebin_fit"):
        for n in PROGRAM_COUNTS:
            for row in run(SimConfig(scheduler=scheduler), seeds, n_local=n, n_client=n):
                rows.append({"scheduler": scheduler, "programs": 2 * n, **row})
    return rows


def e3(seeds: int) -> list[dict]:
    # (sweep name, N, T_coh, CNPU cv, CNPU workers). The programs sweep is run
    # for the calibrated CNPU (one worker) and for two workers. Its point
    # N = 3, one worker is also the default point of the other two sweeps.
    points = [("programs", n, T_COH_MS, 0.3, workers) for n in PROGRAM_COUNTS for workers in (1, 2)]
    points += [("t_coh", N_FOR_SWEEPS, t_coh, 0.3, 1) for t_coh in (5.0, 30.0)]
    points += [("jitter", N_FOR_SWEEPS, T_COH_MS, cv, 1) for cv in (0.1, 0.6)]

    rows = []
    for scheduler in ("baseline", "timebin_fit", "edf", "hybrid", "hybrid_protect"):
        for sweep, n, t_coh, cv, workers in points:
            cfg = SimConfig(
                scheduler=scheduler,
                qubits=n + 1,  # A18
                live_budget_ms=SimConfig.live_budget_ms * t_coh / T_COH_MS,
                cnpu_cv=cv,
                cnpu_workers=workers,
            )
            point = {
                "scheduler": scheduler,
                "sweep": sweep,
                "programs": 2 * n,
                "t_coh_ms": t_coh,
                "cnpu_cv": cv,
                "cnpu_workers": workers,
            }
            for row in run(cfg, seeds, n_local=n, n_client=0, n_server=n):
                rows.append({**point, **row})
    return rows


EXPERIMENTS = {"e1": e1, "e2": e2, "e3": e3}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("which", nargs="*", default=list(EXPERIMENTS), choices=list(EXPERIMENTS))
    parser.add_argument("--seeds", type=int, default=30)
    parser.add_argument("--out", default="results")
    args = parser.parse_args()

    for name in args.which:
        rows = EXPERIMENTS[name](args.seeds)
        path = Path(args.out) / f"{name}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"wrote {path} ({len(rows)} runs)")


if __name__ == "__main__":
    main()

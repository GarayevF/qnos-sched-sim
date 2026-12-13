"""Fit the two free CNPU parameters to the utilization bars of Fig. 5d.

    python scripts/calibrate.py --out results/calibration.csv

Runs Scenario A with the baseline scheduler for N = 1..5, with and without
multitasking, on a grid of (prepare_ms, idle_restart_ms), and reports the
root-mean-square error against the ten values read off the figure.
"""

import argparse
import csv
from dataclasses import replace
from statistics import mean

from qsched.config import SimConfig
from qsched.metrics import utilization
from qsched.run import simulate

# docs/params.md, read off Fig. 5d; index is N - 1
PAPER = {
    True: [0.14, 0.40, 0.51, 0.52, 0.53],
    False: [0.086, 0.073, 0.076, 0.071, 0.077],
}


def mean_utilization(cfg: SimConfig, n: int, multitasking: bool, seeds: int) -> float:
    return mean(
        utilization(simulate(replace(cfg, seed=seed), n, n, multitasking=multitasking))
        for seed in range(1, seeds + 1)
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=10)
    parser.add_argument("--prepare", type=float, nargs="+", default=[3.0, 3.5, 4.0, 4.5])
    parser.add_argument("--restart", type=float, nargs="+", default=[9.0, 11.0, 13.0, 15.0, 17.0, 19.0])
    parser.add_argument("--out", default="results/calibration.csv")
    args = parser.parse_args()

    rows = []
    for prepare_ms in args.prepare:
        for restart_ms in args.restart:
            cfg = SimConfig(prepare_ms=prepare_ms, idle_restart_ms=restart_ms)
            errors = []
            row = {"prepare_ms": prepare_ms, "idle_restart_ms": restart_ms}
            for multitasking, label in ((True, "multi"), (False, "single")):
                for n, target in enumerate(PAPER[multitasking], start=1):
                    u = mean_utilization(cfg, n, multitasking, args.seeds)
                    row[f"{label}_{2 * n}"] = round(u, 4)
                    errors.append(u - target)
            row["rmse"] = round(mean(e * e for e in errors) ** 0.5, 4)
            rows.append(row)
            print(row)

    with open(args.out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    best = min(rows, key=lambda r: r["rmse"])
    print(f"best: prepare_ms={best['prepare_ms']} idle_restart_ms={best['idle_restart_ms']} rmse={best['rmse']}")


if __name__ == "__main__":
    main()

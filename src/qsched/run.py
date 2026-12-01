import argparse
import csv
from dataclasses import asdict, fields
from pathlib import Path

import numpy as np
import simpy

from qsched.cnpu import Cnpu
from qsched.config import SimConfig
from qsched.metrics import network_starts, utilization
from qsched.model import Node, Record
from qsched.schedulers import SCHEDULERS
from qsched.workloads import scenario_a


def simulate(cfg: SimConfig, n_local: int = 1, n_client: int = 1) -> list[Record]:
    """Run Scenario A until every program has finished. Returns the event log."""
    env = simpy.Environment()
    # Separate streams per source, so a program sees the same delays under
    # every scheduler and for any number of other programs.
    entangle_seed, local_seed, client_seed = np.random.SeedSequence(cfg.seed).spawn(3)
    entangle_rng = np.random.default_rng(entangle_seed)

    node = Node(env, cfg, SCHEDULERS[cfg.scheduler](), lambda: entangle_rng.exponential(cfg.entanglement_mean_ms))
    programs = scenario_a(env, node, Cnpu(env, cfg), cfg, local_seed.spawn(n_local), client_seed.spawn(n_client))
    env.run(until=env.all_of(programs))
    return node.log


def write_log(log: list[Record], path: str):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=[field.name for field in fields(Record)])
        writer.writeheader()
        writer.writerows(asdict(r) for r in log)


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description="Run Scenario A once and print utilization.")
    parser.add_argument("--local", type=int, default=1, help="number of local (LGT-like) programs")
    parser.add_argument("--client", type=int, default=1, help="number of client (DQC-client-like) programs")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--scheduler", default="baseline", choices=sorted(SCHEDULERS))
    parser.add_argument("--late-start", default="use_rest", choices=["use_rest", "skip"])
    parser.add_argument("--entanglement-mean", type=float, default=SimConfig.entanglement_mean_ms, help="ms")
    parser.add_argument("--log", help="write the event log to this CSV file")
    args = parser.parse_args(argv)

    cfg = SimConfig(
        seed=args.seed,
        scheduler=args.scheduler,
        late_start=args.late_start,
        entanglement_mean_ms=args.entanglement_mean,
    )
    log = simulate(cfg, args.local, args.client)
    if args.log:
        write_log(log, args.log)

    windows = [r for r in log if r.kind == "entangle"]
    starts = network_starts(log)
    print(f"programs         {args.local} local + {args.client} client, scheduler {cfg.scheduler}, seed {cfg.seed}")
    print(f"simulated time   {max(r.end_ms for r in log):.1f} ms")
    print(f"utilization      {utilization(log):.3f}")
    print(f"entanglement     {sum(r.success for r in windows)} successes in {len(windows)} windows")
    print(f"late net starts  {starts['late']} of {starts['activations']}, mean delay {starts['mean_late_ms']:.2f} ms")


if __name__ == "__main__":
    main()

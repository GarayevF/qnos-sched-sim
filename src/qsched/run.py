import argparse
import csv
from dataclasses import asdict, fields
from pathlib import Path

import numpy as np
import simpy

from qsched.cnpu import Cnpu
from qsched.config import SimConfig
from qsched.metrics import summarize
from qsched.model import Node, Record
from qsched.schedulers import SCHEDULERS
from qsched.workloads import start_programs


def simulate(
    cfg: SimConfig, n_local: int = 1, n_client: int = 1, n_server: int = 0, multitasking: bool = True
) -> list[Record]:
    """Run the given programs until all have finished. Returns the event log."""
    env = simpy.Environment()
    # Separate streams per source, so a program sees the same delays under
    # every scheduler and for any number of other programs.
    entangle_seed, program_seed, restart_seed = np.random.SeedSequence(cfg.seed).spawn(3)
    entangle_rng = np.random.default_rng(entangle_seed)

    node = Node(env, cfg, SCHEDULERS[cfg.scheduler](), lambda: entangle_rng.exponential(cfg.entanglement_mean_ms))
    cnpu = Cnpu(env, cfg, np.random.default_rng(restart_seed))
    counts = {"local": n_local, "client": n_client, "server": n_server}
    env.run(until=env.all_of(start_programs(env, node, cnpu, cfg, counts, program_seed, multitasking)))
    return node.log


def write_log(log: list[Record], path: str):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=[field.name for field in fields(Record)])
        writer.writeheader()
        writer.writerows(asdict(r) for r in log)


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(
        description="Run one simulation and print its metrics. Scenario A is local + client "
        "programs on one qubit, Scenario B is local + server programs on several."
    )
    parser.add_argument("--local", type=int, default=1, help="number of local (LGT-like) programs")
    parser.add_argument("--client", type=int, default=1, help="number of client (DQC-client-like) programs")
    parser.add_argument("--server", type=int, default=0, help="number of server (DQC-server-like) programs")
    parser.add_argument("--qubits", type=int, default=SimConfig.qubits)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--scheduler", default="baseline", choices=sorted(SCHEDULERS))
    parser.add_argument("--no-multitasking", action="store_true", help="run the programs one after another")
    parser.add_argument("--late-start", default="use_rest", choices=["use_rest", "skip"])
    parser.add_argument("--entanglement-mean", type=float, default=SimConfig.entanglement_mean_ms, help="ms")
    parser.add_argument("--log", help="write the event log to this CSV file")
    args = parser.parse_args(argv)

    cfg = SimConfig(
        seed=args.seed,
        scheduler=args.scheduler,
        qubits=args.qubits,
        late_start=args.late_start,
        entanglement_mean_ms=args.entanglement_mean,
    )
    log = simulate(cfg, args.local, args.client, args.server, not args.no_multitasking)
    if args.log:
        write_log(log, args.log)

    print(f"programs  {args.local} local + {args.client} client + {args.server} server")
    print(f"scheduler {cfg.scheduler}, seed {cfg.seed}, {cfg.qubits} qubit(s)")
    for name, value in summarize(log, cfg.live_budget_ms).items():
        print(f"{name:24s}{value:10.3f}")


if __name__ == "__main__":
    main()

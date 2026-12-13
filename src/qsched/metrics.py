"""Metrics, all computed from the event log of one run."""

from statistics import mean

import numpy as np

from qsched.model import Record


def blocks(log: list[Record], kind: str = "") -> list[Record]:
    """Block records, optionally only those of one program kind (local, client, server)."""
    return [r for r in log if r.kind == "block" and r.process.startswith(kind)]


def utilization(log: list[Record]) -> float:
    """The paper's T_util: busy time over total time, with entanglement
    windows removed from the total (Methods, "Metrics")."""
    busy = sum(r.end_ms - r.start_ms for r in log if r.kind == "block")
    entangling = sum(r.end_ms - r.start_ms for r in log if r.kind == "entangle")
    total = max(r.end_ms for r in log)
    return busy / (total - entangling)


def network_starts(log: list[Record]) -> dict:
    """How often the network process started after its bin had begun."""
    delays = [r.start_ms - r.bin_start_ms for r in log if r.kind in ("entangle", "bin_skipped")]
    late = [d for d in delays if d > 0]
    return {
        "activations": len(delays),
        "late": len(late),
        "mean_late_ms": mean(late) if late else 0.0,
    }


def ran_other_share(log: list[Record]) -> float:
    """Share of client entanglement waits during which some other block was started."""
    starts = sorted(r.start_ms for r in blocks(log))
    waits = filled = 0
    for name in {r.process for r in blocks(log, "client")}:
        own = [r for r in log if r.process == name]
        for request, block in zip(own, own[1:]):
            if request.kind != "request":
                continue
            waits += 1
            filled += any(request.start_ms <= t < block.start_ms for t in starts)
    return filled / waits if waits else float("nan")


def locals_between_clients(log: list[Record]) -> float:
    """Average number of local blocks between two consecutive client blocks."""
    order = sorted(blocks(log), key=lambda r: r.start_ms)
    gaps = []
    count = None  # None until the first client block
    for r in order:
        if r.process.startswith("client"):
            if count is not None:
                gaps.append(count)
            count = 0
        elif count is not None and r.process.startswith("local"):
            count += 1
    return mean(gaps) if gaps else float("nan")


def summarize(log: list[Record], live_budget_ms: float) -> dict:
    """One row of numbers for a run. Entries that do not apply are NaN."""
    nan = float("nan")
    total_ms = max(r.end_ms for r in log)
    starts = network_starts(log)
    windows = [r for r in log if r.kind == "entangle"]
    lives = [r.live_ms for r in blocks(log, "server") if r.live_ms is not None]
    local_waits = [r.start_ms - r.ready_ms for r in blocks(log, "local")]
    return {
        "total_ms": total_ms,
        "utilization": utilization(log),
        "late_share": starts["late"] / starts["activations"] if starts["activations"] else nan,
        "mean_late_ms": starts["mean_late_ms"],
        "bins_skipped": sum(r.kind == "bin_skipped" for r in log),
        "failed_windows": sum(not r.success for r in windows),
        "miss_rate": mean(t > live_budget_ms for t in lives) if lives else nan,
        "live_mean_ms": mean(lives) if lives else nan,
        "live_median_ms": float(np.median(lives)) if lives else nan,
        "live_p95_ms": float(np.percentile(lives, 95)) if lives else nan,
        "local_wait_mean_ms": mean(local_waits) if local_waits else nan,
        "local_wait_p95_ms": float(np.percentile(local_waits, 95)) if local_waits else nan,
        "local_per_s": 1000 * len(local_waits) / total_ms,
        "client_per_s": 1000 * len(blocks(log, "client")) / total_ms,
        "server_per_s": 1000 * len(lives) / total_ms,
        "ran_other_share": ran_other_share(log),
        "locals_between_clients": locals_between_clients(log),
    }

from statistics import mean

from qsched.model import Record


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

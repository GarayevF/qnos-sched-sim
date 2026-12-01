from dataclasses import dataclass


@dataclass
class SimConfig:
    """Parameters of one simulation run. All times are in milliseconds.

    Sources for each default are in docs/params.md (paper values) and
    docs/assumptions.md (A1-A15).
    """

    seed: int = 1
    scheduler: str = "baseline"

    time_bin_ms: float = 10.0
    qubits: int = 1

    entanglement_mean_ms: float = 5.0  # A2, placeholder
    late_start: str = "use_rest"  # A4: "use_rest" or "skip"

    local_block_ms: float = 2.4
    client_block_ms: float = 0.66  # part of C1 after the qubit is delivered

    qnpu_to_cnpu_ms: float = 0.20
    cnpu_to_qnpu_ms: float = 0.31  # A15
    client_compute_ms: float = 0.38
    prepare_ms: float = 2.33  # A5, measured for S2 only
    cnpu_cv: float = 0.30
    spike_prob: float = 0.0  # A5, placeholder
    spike_ms: float = 10.0  # A5, placeholder
    cnpu_workers: int = 1

    local_iterations: int = 100
    client_iterations: int = 60

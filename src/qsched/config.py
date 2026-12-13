from dataclasses import dataclass


@dataclass
class SimConfig:
    """Parameters of one simulation run. All times are in milliseconds.

    Sources for each default are in docs/params.md (paper values),
    docs/assumptions.md (A1-A19) and docs/calibration.md (fitted values).
    """

    seed: int = 1
    scheduler: str = "baseline"

    time_bin_ms: float = 10.0
    qubits: int = 1

    entanglement_mean_ms: float = 5.0  # A2, placeholder
    late_start: str = "use_rest"  # A4: "use_rest" or "skip"
    guard_ms: float = 0.0  # margin kept before a bin start by the time-bin policies
    live_budget_ms: float = 8.95  # A9

    local_block_ms: float = 2.4
    client_block_ms: float = 0.66  # part of C1 after the qubit is delivered
    server_s1_ms: float = 0.44  # part of S1 after the qubit is delivered
    server_s2_ms: float = 0.53

    qnpu_to_cnpu_ms: float = 0.20
    cnpu_to_qnpu_ms: float = 0.31  # A15
    client_compute_ms: float = 0.38
    await_delta_ms: float = 0.88  # server waits for the client's message
    prepare_ms: float = 4.0  # A5, fitted to Fig. 5d
    server_prepare_ms: float = 2.33  # S2, measured
    cnpu_cv: float = 0.30
    idle_restart_ms: float = 15.0  # A16, fitted to Fig. 5d
    spike_prob: float = 0.02  # A17
    spike_ms: float = 10.0  # A17
    cnpu_workers: int = 1

    local_iterations: int = 100
    client_iterations: int = 60
    server_iterations: int = 60

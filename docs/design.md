# Simulator design

A discrete-event simulation of one QNodeOS node, written with SimPy. Time is in milliseconds. Parameters are in [params.md](params.md), modelling choices in [assumptions.md](assumptions.md).

## What is simulated

One node: a QNPU with one processor, a QDevice with `qubits` qubits, and a CNPU that feeds subroutines to the QNPU. The remote node is not simulated (A1). The network schedule is a fixed sequence of 10 ms bins starting at t = 0.

## Entities

| Entity | Role | Module |
|---|---|---|
| `Subroutine` | A quantum block: duration, qubits needed, and whether it starts with an entanglement request. | `model.py` |
| `UserProcess` | One per program. Holds at most one pending subroutine (A13), its state, and the time it last became ready. | `model.py` |
| `NetworkProcess` | Kernel process. Queue of processes waiting for entanglement. Ready at a bin start if a request is pending. | `network.py` |
| `Node` | The QNPU. Owns the processes, the free-qubit count, the dispatcher loop, the bin clock and the event log. | `model.py` |
| `Cnpu` | Delay model between subroutines: latencies plus work on shared workers (A5). | `cnpu.py` |
| Programs | SimPy processes that play the CNPU side of a program: prepare, send, wait for the result, repeat. | `workloads.py` |
| Scheduler | One method, `pick(node)`, that returns the process to run next or `None` to stay idle. | `schedulers.py` |

The original plan had a separate `Qubit` entity with a deadline. Scenario A never keeps a qubit alive between blocks, so for now a free-qubit counter is enough. Per-qubit creation times come with the server-style program in Milestone 3.

### Program types in Milestone 1

- **Local (LGT-like):** repeated 2.4 ms blocks on one qubit. Between blocks the CNPU spends `prepare_ms` on the next one.
- **Client (DQC-client-like):** each iteration is one block that starts with an entanglement request. After the qubit is delivered, 0.66 ms of gates and measurement follow. Between iterations: compute δ (0.38 ms), then prepare the next block.

## Process states

```mermaid
stateDiagram-v2
    direction LR
    state "User process" as U {
        [*] --> Idle
        Idle --> Ready: subroutine arrives from CNPU
        Ready --> Running: scheduler picks it
        Running --> Waiting: block starts with entanglement request
        Waiting --> Ready: entangled qubit delivered
        Running --> Idle: block finished
    }
    state "Network process" as N {
        [*] --> NWaiting
        NWaiting --> NReady: bin starts and a request is pending
        NReady --> NRunning: scheduler picks it
        NRunning --> NWaiting: success, or bin ends
    }
```

A block with an entanglement request is dispatched twice. The first dispatch only issues the request and puts the process into waiting; it takes no time (A12). After delivery the process is ready again, and the second dispatch runs the local part. The block is never interrupted once its local part starts.

## Events

| Event | Effect |
|---|---|
| Subroutine arrives | Process goes idle → ready, `ready_since = now`. Dispatcher is woken. |
| Bin starts | If a request is pending, network process → ready, remembering this bin's start time. Dispatcher is woken. |
| Block finishes | Qubits released (including a delivered one), process → idle, the CNPU thread is told. |
| Entanglement succeeds | Request removed, one qubit handed to the requester, which → ready. |
| Bin ends during attempts | Attempt fails, request stays pending (A2). |

The dispatcher is a single SimPy process, which matches the single QNPU core. When the processor is free it asks the scheduler for a process. If the answer is `None`, it sleeps until the next wake-up.

## Baseline scheduler (P0)

```
pick(node):
    if network process is ready:
        return network process
    for p in ready user processes, ordered by ready_since:   # FCFS
        if node has enough free qubits for p's block:        # A8
            return p
    return None                                              # stay idle

run network process at time now:
    bin_end = bin_start + bin length
    if now > bin_start and late_start == "skip":   give up this bin      # A4
    if no free qubit:                              give up this bin      # A14
    serve the oldest pending request:
        t = sample time-to-success                                       # A2
        occupy processor until min(now + t, bin_end)                     # A3
        if now + t < bin_end: deliver qubit, requester becomes ready
    network process -> waiting
```

The network process wins only when the processor is free, because the scheduler never interrupts a running block. That is how the late-start case appears: a request is pending, the dispatcher starts a 2.4 ms local block a little before a bin starts, and the network process has to wait until the block ends.

## Scenarios

- **Scenario A (client-like node, Q = 1):** N local and N client programs started together, matching Fig. 5d. Used to check the baseline (Milestone 2) and to test time-bin-aware admission (Milestone 3).
- **Scenario B (server-like node, Q ≥ 2):** server-style programs keep a qubit alive between S1 and S2 while other programs compete for the processor. The paper's nodes have one qubit each, so two live states never compete on the same node there. Scenario B is a what-if extension beyond the paper's hardware, and the report will say so. It is built in Milestone 3.

## Randomness

One seed per run, split with `numpy.random.SeedSequence` into separate streams: one for entanglement and one for each program's CNPU thread. Each program then sees the same delay sequence under every scheduler. Policies are compared on the same workload, which narrows the confidence intervals of the differences.

## Output

Every run keeps an event log. Each record has a start, an end, a process, a kind (`block`, `request`, `entangle`, `bin_skipped`) and, for network records, the bin start. `run.py` can write it to CSV. `scripts/gantt.py` draws a Gantt chart from that CSV. Metrics are computed from the log, not from counters spread through the code.

Utilization follows the paper: `busy / (T_total − T_entangle)`. Here `busy` is the total time of user blocks, `T_entangle` the total time of entanglement windows, and `T_total` the time the last record ends.

## Differences from the original plan

- Schedulers live in one module until there are enough of them to split.
- There is no `Qubit` class yet (see above).
- Sweeps, CSV result tables and pandas come with the experiments (Milestone 4).

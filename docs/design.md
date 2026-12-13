# Simulator design

A discrete-event simulation of one QNodeOS node, written with SimPy. Time is in milliseconds. Parameters are in [params.md](params.md), modelling choices in [assumptions.md](assumptions.md).

## What is simulated

One node: a QNPU with one processor, a QDevice with `qubits` qubits, and a CNPU that feeds subroutines to the QNPU. The remote node is not simulated (A1). The network schedule is a fixed sequence of 10 ms bins starting at t = 0.

## Entities

| Entity | Role | Module |
|---|---|---|
| `Subroutine` | A quantum block: duration, whether it starts with an entanglement request, and whether it leaves the entangled qubit alive. | `model.py` |
| `UserProcess` | One per program. Holds at most one pending subroutine (A13), its state, the time it last became ready, and the delivery time of the entangled qubit it holds, if any. | `model.py` |
| `NetworkProcess` | Kernel process. Queue of processes waiting for entanglement. Ready at a bin start if a request is pending. | `model.py` |
| `Node` | The QNPU. Owns the processes, the free-qubit count, the dispatcher loop, the bin clock and the event log. | `model.py` |
| `Cnpu` | Delay model between subroutines: latencies, work on shared workers (A5) and the idle restart delay (A16). | `cnpu.py` |
| Programs | SimPy processes that play the CNPU side of a program: prepare, send, wait for the result, repeat. | `workloads.py` |
| Scheduler | One method, `pick(node)`, that returns the process to run next or `None` to stay idle. | `schedulers.py` |

There is no separate `Qubit` class. A program never holds more than one entangled qubit, so the process stores its delivery time, and the node keeps a count of free qubits. The qubit's deadline is the delivery time plus the live budget (A9).

### Program types

- **Local (LGT-like):** repeated 2.4 ms blocks on one qubit.
- **Client (DQC-client-like):** each iteration is one block that starts with an entanglement request. After the qubit is delivered, 0.66 ms of gates and measurement follow. Then the CNPU computes δ (0.38 ms).
- **Server (DQC-server-like):** block S1 requests entanglement, runs 0.44 ms after delivery and leaves the qubit alive. The CNPU waits for the client's message (0.88 ms) and prepares S2 (2.33 ms). S2 measures the qubit (0.53 ms). The qubit's live time runs from delivery to the end of S2. Alone on a node this gives about 4.7 ms, close to the 4.8 ms of Fig. 4d.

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

## The other policies

All of them are non-preemptive, like the baseline. They differ in the order of the ready queue and in whether a block may start.

```
fits_before_bin(p):                                   # time-bin admission
    if no request is pending:           return true
    if p's block only issues a request: return true   # takes no time
    if p holds a live qubit:            return true   # holding it back would age the qubit
    return now + duration(p) <= next bin start - guard          # A7

edf order: processes holding a live qubit, by deadline; then the rest, FCFS
```

| Policy | Queue order | Admission | Network process |
|---|---|---|---|
| P0 `baseline` | FCFS | none | first |
| P1a `timebin_hold` | FCFS | if the first runnable block does not fit, stay idle | first |
| P1b `timebin_fit` | FCFS | run the first runnable block that fits | first |
| P2 `edf` | EDF | none | first |
| P3 `hybrid` | EDF | as P1b | first |
| `hybrid_protect` | EDF | as P1b | held back while a live qubit is at risk |

A qubit is at risk when its deadline falls before the end of the current bin and has not passed yet. An entanglement window can last until the bin ends, so starting one could make that qubit miss. A qubit already past its deadline is lost either way and is not waited for. Once the at-risk qubit's block has run, the network process starts late and uses the rest of the bin (A4). This variant gives up the rule that the network process always goes first.

## Scenarios

- **Scenario A (client-like node, Q = 1):** N local and N client programs started together, matching Fig. 5d. Used to check the baseline and to test time-bin-aware admission.
- **Scenario B (server-like node, Q = N + 1):** N server and N local programs. Server programs keep a qubit alive between S1 and S2 while everything else competes for the processor. The paper's nodes have one qubit each, so two live states never compete on the same node there. Scenario B is a what-if extension beyond the paper's hardware.

"Multitasking disabled" (A6) runs the same programs one after another.

## Randomness

One seed per run, split with `numpy.random.SeedSequence` into separate streams: one for entanglement, one for each program's CNPU thread and one for the idle restart delays. Each program then sees the same work times under every scheduler. Policies are compared on the same workload, which narrows the confidence intervals of the differences.

## Output

Every run keeps an event log. Each record has a start, an end, a process, a kind (`block`, `request`, `entangle`, `bin_skipped`) and, for network records, the bin start. Block records also carry the time the process became ready and, if the block released an entangled qubit, how long that qubit lived. `run.py` can write it to CSV. `scripts/gantt.py` draws a Gantt chart from that CSV. Metrics are computed from the log, not from counters spread through the code.

Utilization follows the paper: `busy / (T_total − T_entangle)`. Here `busy` is the total time of user blocks, `T_entangle` the total time of entanglement windows, and `T_total` the time the last record ends.

## Metrics

| Metric | Definition |
|---|---|
| Utilization | as above |
| Deadline miss rate | share of server iterations whose qubit lived longer than the budget |
| Live time | mean, median and 95th percentile over server iterations |
| Late starts | share of network-process activations that began after their bin start, and their mean delay |
| Failed windows, skipped bins | entanglement windows that reached the bin end without success; bins given up (A4, A14) |
| Throughput | finished iterations per second, per program kind |
| Local wait | time a local block spent ready before it started: mean and 95th percentile |

## Differences from the original plan

- Schedulers live in one module; the network process lives in `model.py` next to the dispatcher that runs it.
- There is no `Qubit` class (see above).
- `hybrid_protect` replaces the planned "deadline first at a bin start" switch. The planned rule only moved a block that was already ready in front of the network process. In Scenario B the block of the qubit at risk has usually not arrived yet when the bin starts, so the rule would rarely apply.
- The experiments include a run with two CNPU workers, which the plan did not have. The reason is in [findings.md](findings.md).

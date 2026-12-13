# Parameters from the QNodeOS paper

Source: Delle Donne et al., "An operating system for executing applications on quantum network nodes", *Nature* 639, 321–328 (2025). Local copy: `papers/qnodes_supplementary.pdf`. Despite the file name, this is the main article (12 pages, with Methods). The Supplementary Information is not available, so anything the paper defers to it (sections 2.5, 4.4, 4.6, 5.1, 5.2, 5.3) is unverified.

Checked against the PDF on 2026-12-01.

Tags:
- **[TEXT]**: stated in the text or a caption. The page number is the journal page.
- **[FIG≈]**: read off a figure. The figure pages were rendered at high resolution and measured, so these are accurate to roughly ±0.02 ms or ±0.01 utilization. They are still readings, not reported numbers.

## Hardware and timing

| Parameter | Value | Tag | Where |
|---|---|---|---|
| Time-bin length | 10 ms, consecutive bins, fixed schedule, all bins assigned to the client–server pair | TEXT | Methods, "Experiment procedure"; p. 326 |
| QNPU–QDevice tick | 100 kHz (10 μs); one bin = 1,000 cycles | TEXT | Methods, "QDevice model" and "Experiment procedure" |
| QNPU processor | one core of a Zynq-7000 (ARM Cortex-A9, 667 MHz), FreeRTOS | TEXT | Methods, "NV QNPU implementation" |
| Qubits per node | 1 | TEXT | p. 324, Methods |
| Server coherence time T_coh (with dynamical decoupling) | 13 ± 2 ms | TEXT | p. 324, Methods |
| Entangled-state fidelity | 0.72 ± 0.02 | TEXT | p. 324 |
| CNPU–QNPU link | TCP over Gigabit Ethernet, ping round trip about 0.1 ms | TEXT | Methods, "NV CNPU implementation" |
| CNPU | one Python process on a 4-core PC; each program is a thread; Linux schedules them | TEXT | Methods, "Scheduler implementations" |

## Scheduler (baseline)

All of the following are [TEXT] (p. 324 and Methods):
- Priority-based and non-preemptive. Non-preemptive is chosen on purpose, so quantum states are not left in memory while a block is paused.
- The network process (kernel process) has the highest priority.
- User processes of equal priority are served first-come-first-served.
- A running user block can hold up the network process, so local operations can run inside a bin already reserved by the network schedule.
- Entanglement generation cannot run at the same time as local operations on current hardware (p. 322).
- Process states: idle, ready, running, waiting. The network process is ready when a bin starts and waiting after it finishes. It is never idle. A user process is ready when it has a pending subroutine, idle when it has none, and waiting after it requests entanglement until the qubit is delivered.
- Socket rule: while a request socket is open, a request from the creator alone is enough for the network stack to handle it in the next matching bin.

## Delegated computation (DQC) experiment

| Parameter | Value | Tag | Where |
|---|---|---|---|
| Circuit executions | 7,200 (6 parameter sets × k = 1,200) | TEXT | Fig. 4b caption |
| Discard threshold on server qubit live time | 8.95 ms (fidelity ≥ 0.667 in their depolarizing model) | TEXT | Methods, "Filtering" |
| Executions discarded by that filter | 146 of 7,200 (2.0%) | TEXT | Methods, "Filtering"; p. 324 says 2% |
| Average server qubit live time | about 4.8 ± 0.8 ms (spike iterations excluded) | TEXT | Fig. 4d caption |
| Share of live time due to CNPU processing | more than 50% | TEXT | p. 324 |
| CNPU processing time variability | standard deviation 30% | TEXT | p. 324 (details in SI 4.6) |

The main text says iterations were discarded when "CNPU latencies spiked by more than 8.95 ms". Methods says executions "exceeding 8.95 ms duration" of server live time. We follow Methods: live time > 8.95 ms counts as a miss.

**Fig. 4d: server live-time breakdown [FIG≈], ms**

| Segment | Duration |
|---|---|
| Entanglement success until S1 finishes | 0.44 |
| QNPU → CNPU latency | 0.30 |
| Await message δ from client | 0.88 |
| CNPU prepares S2 | 2.33 |
| CNPU → QNPU latency | 0.31 |
| S2 start until measurement | 0.53 |
| **Total** | **4.79** (caption: about 4.8) |

CNPU-related segments (0.30 + 2.33 + 0.31) make up 61% of the total, consistent with the ">50%" statement.

**Fig. 4d: client side [FIG≈], ms:** entanglement success until C1 finishes 0.66; QNPU → CNPU 0.20; compute δ 0.38; client-to-server message (CC) 0.39.

## Multitasking experiments

| Parameter | Value | Tag | Where |
|---|---|---|---|
| LGT subroutine (L1) duration | about 2.4 ms; one L1 = six init/rotate/measure rounds on one qubit | TEXT | p. 326, Fig. 5a caption |
| First multitasking run | 1 LGT (k = 1,000) + 1 DQC-client (k = 200) on the client, 1 DQC-server (k = 200, 400 subroutines) on the server | TEXT | Fig. 5c caption |
| LGT blocks between DQC iterations, 1 DQC + 1 LGT | one or two in most cases | TEXT | p. 326 |
| Wait for the next subroutine of the same process | up to 150 ms with 1 DQC + 1 LGT; up to 8 ms with more programs "as there are more CNPU processes independently submitting subroutines" | TEXT | p. 326–327 |
| Late-start case | client ready to entangle, next bin starts at t, scheduler runs an LGT block that ends after t, network process starts late | TEXT | p. 327 |
| Entanglement during the LGT runs | mocked (weak coherent pulses); rates and latencies comparable to real entanglement | TEXT | Methods, "Multitasking: delegated computation and LGT" |

**Scaling experiment (Fig. 5d), the validation target.** For N = 1…5, started together: N LGT programs (k = 100) and N DQC-client programs (k = 60) on the client, N DQC-server programs (k = 60) on the server. Each run was repeated with multitasking disabled. [TEXT]

Utilization definition [TEXT, Methods "Metrics" and last Methods section]: `T_util = 1 − T_idle / T_total`. T_idle is the time the QDevice executes no physical instruction. T_total is the length of the whole experiment **minus the time spent in entanglement-generation windows**. The paper removes those windows in both the multitasking and non-multitasking runs because their length is random.

| Programs on client (2N) | 2 | 4 | 6 | 8 | 10 |
|---|---|---|---|---|---|
| Multitasking [FIG≈] | 0.14 | 0.40 | 0.51 | 0.52 | 0.53 |
| No multitasking [FIG≈] | 0.086 | 0.073 | 0.076 | 0.071 | 0.077 |

Error bars (standard deviation) are about ±0.005 for most bars and about ±0.035 for the multitasking bar at 4 programs.

Other statistics from the same experiment [TEXT, Methods]:
- When a DQC process goes into waiting, the scheduler runs another process 56% of the time for N = 1, 81% for N = 2, 99% for N > 2.
- Average number of consecutive LGT subroutines between DQC subroutines: 0.83 for N = 1, rising to 1.65 for N = 5.

These two statistics are not used for calibration. They are kept as an independent check ([calibration.md](calibration.md)).

## Not in the main text

- Entanglement generation time and success probability (SI 5.1).
- The distribution of CNPU delays. Only the 30% figure and the "up to" bounds above are given.
- Preparation time of C1 and L1. Only S2's preparation time (2.33 ms) is shown.
- What "multitasking disabled" means exactly.
- Whether a network process that starts late uses the rest of its bin.
- How many entanglement requests one bin can serve.

The dataset at https://doi.org/10.4121/6aa42f05-6823-4848-b235-3ea19e39f4ae may contain event traces that answer some of these.

# Assumptions

These are the modelling choices the paper does not settle. Each numeric one is a field in `SimConfig` (`src/qsched/config.py`). The structural ones are fixed in code for now. They would only become switches if an experiment needs them.

"Placeholder" means the default value is a guess that keeps the simulator running. It will be calibrated in Milestone 2 or swept, and it must not be reported as a measured value.

| ID | Assumption | Config field (default) | Basis |
|---|---|---|---|
| A1 | The remote node is ready whenever a bin starts. Only this node is simulated. | — | Socket rule (Methods). It ignores the case in Fig. 5b where the server is still busy with S2. |
| A2 | Entanglement time-to-success is exponential. If it has not succeeded by the end of the bin, the request stays pending and is retried in the next bin. | `entanglement_mean_ms` (5.0, placeholder) | Not in the main text. Utilization excludes entanglement windows, so this value mainly affects ordering, not the utilization denominator. |
| A3 | Entanglement attempts occupy the QNPU processor and the QDevice. No user block runs at the same time. | — | Supported by the text: entanglement cannot run alongside local operations (p. 322). |
| A4 | A network process that starts late uses the rest of its bin. The alternative is to give up the bin and wait for the next one. | `late_start` ("use_rest"; or "skip") | Not in the main text. |
| A5 | CNPU model, see below. | `prepare_ms` (2.33), `cnpu_cv` (0.30), `spike_prob` (0.0, placeholder), `spike_ms` (10.0, placeholder), `cnpu_workers` (1) | Prepare time is the measured S2 value, used for every subroutine. 30% is from p. 324. |
| A6 | "Multitasking disabled" means the programs run one after another. | — (Milestone 2) | Not in the main text. |
| A7 | The scheduler knows each block's duration before it starts. | — | Needed only by the time-bin-aware policy (Milestone 3). |
| A8 | A ready process whose block cannot get the qubits it needs is skipped. It does not block the queue. | — | Not in the main text. With one qubit this is what lets the delivered DQC block run before older LGT blocks. |
| A9 | Live-time budget 8.95 ms, scaled with T_coh in sweeps. | — (Milestone 3) | Methods, "Filtering". |
| A10 | The network process serves at most one request per bin: the oldest one that was pending when the bin started. A request made after a bin starts waits for the next bin. | — | Follows the state description (ready at bin start, waiting after it finishes). The paper does not say how several pending requests share a bin. |
| A11 | A block's whole duration counts as QDevice busy time. | — | The paper's block durations (2.4 ms, 0.66 ms) include QNPU overhead, so they slightly overstate pure QDevice time. |
| A12 | Scheduling decisions, context switches and issuing an entanglement request take no time. Time is continuous; the 10 μs tick is ignored. | — | Each is well below the millisecond scale of blocks and bins. |
| A13 | Each program has at most one subroutine in flight. The CNPU sends the next one only after it gets the previous result back. | — | p. 326: the QNPU "must wait until the CNPU sends the next subroutine for P". |
| A14 | If no qubit is free when the network process runs, it gives up that bin. | — | Cannot happen with one qubit and the Scenario A programs. Matters for Scenario B. |
| A15 | The CNPU → QNPU latency of the client is the same as the server's (0.31 ms). | `cnpu_to_qnpu_ms` (0.31) | Fig. 4d shows this segment only for the server. |

## A5: CNPU model

Each program has its own CNPU thread. Between two subroutines of the same program the thread does:

1. Receive the result: QNPU → CNPU latency (`qnpu_to_cnpu_ms`).
2. Classical work, e.g. computing δ for a DQC-client (`client_compute_ms`).
3. Prepare the next subroutine (`prepare_ms`).
4. Send it: CNPU → QNPU latency (`cnpu_to_qnpu_ms`).

The two latencies run in parallel for all programs. Steps 2 and 3 need one of `cnpu_workers` shared workers. The default of 1 reflects that all program threads live in one Python process, where the interpreter lock lets only one thread run Python code at a time (Methods, "Scheduler implementations").

Work times are lognormal with mean `prepare_ms` (or `client_compute_ms`) and coefficient of variation `cnpu_cv`. With probability `spike_prob` a spike of `spike_ms` is added.

**Why this shape and not one shared queue:** multitasking raises utilization only by overlapping waits of different programs. Time spent on a single shared worker does not overlap. If all CNPU delay sat on one worker, Fig. 5d could not rise from 0.08 to 0.5. The paper also says waits drop "as there are more CNPU processes independently submitting subroutines" (p. 327). The shared worker is kept because something must make utilization level off at about 0.5. Milestone 2 will show whether this split can match both curves. If it can't, the model changes, and this file is updated.

**Known gap:** the default `prepare_ms` is the S2 value. With it, one LGT program alone would keep the QDevice busy about half the time, far above the paper's ~0.08 without multitasking. So L1 and C1 preparation on the real CNPU must have taken much longer, which fits the "up to 150 ms" waits. This is exactly what Milestone 2 calibrates. Until then, absolute utilization numbers from the simulator mean nothing.

## Changes from the original plan

- A3 is now backed by the paper text, not just assumed.
- The utilization definition is settled. Entanglement windows are subtracted from T_total (Methods), so A2 no longer competes with A5 when fitting Fig. 5d.
- A5 changed from "a single shared server" to per-program latency plus a shared worker, for the reason above.
- A10–A15 are new.

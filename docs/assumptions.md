# Assumptions

These are the modelling choices the paper does not settle. Each numeric one is a field in `SimConfig` (`src/qsched/config.py`). The structural ones are fixed in code for now. They would only become switches if an experiment needs them.

"Placeholder" means the default value is a guess that keeps the simulator running. "Fitted" means the value was chosen to match Fig. 5d ([calibration.md](calibration.md)). Neither kind may be reported as a measured value.

| ID | Assumption | Config field (default) | Basis |
|---|---|---|---|
| A1 | The remote node is ready whenever a bin starts. Only this node is simulated. | — | Socket rule (Methods). It ignores the case in Fig. 5b where the server is still busy with S2. |
| A2 | Entanglement time-to-success is exponential. If it has not succeeded by the end of the bin, the request stays pending and is retried in the next bin. | `entanglement_mean_ms` (5.0, placeholder) | Not in the main text. Utilization excludes entanglement windows, so this value mainly affects ordering, not the utilization denominator. |
| A3 | Entanglement attempts occupy the QNPU processor and the QDevice. No user block runs at the same time. | — | Supported by the text: entanglement cannot run alongside local operations (p. 322). |
| A4 | A network process that starts late uses the rest of its bin. The alternative is to give up the bin and wait for the next one. | `late_start` ("use_rest"; or "skip") | Not in the main text. |
| A5 | CNPU model, see below. | `prepare_ms` (4.0, fitted), `server_prepare_ms` (2.33), `cnpu_cv` (0.30), `cnpu_workers` (1) | S2's prepare time is measured (Fig. 4d). The paper gives no prepare time for L1, C1 or S1, so that one is fitted. 30% is from p. 324. |
| A6 | "Multitasking disabled" means the programs run one after another. | `multitasking` argument of `simulate` | Not in the main text. |
| A7 | The scheduler knows each block's duration before it starts. | — | Needed only by the time-bin policies. |
| A8 | A ready process whose block cannot get the qubits it needs is skipped. It does not block the queue. | — | Not in the main text. With one qubit this is what lets the delivered DQC block run before older LGT blocks. |
| A9 | Live-time budget 8.95 ms, scaled in proportion to T_coh in sweeps. An iteration whose qubit lives longer is a deadline miss. It still runs to the end, as in the paper, where such runs were filtered out afterwards. | `live_budget_ms` (8.95) | Methods, "Filtering". |
| A10 | The network process serves at most one request per bin: the oldest one that was pending when the bin started. A request made after a bin starts waits for the next bin. | — | Follows the state description (ready at bin start, waiting after it finishes). The paper does not say how several pending requests share a bin. |
| A11 | A block's whole duration counts as QDevice busy time. | — | The paper's block durations (2.4 ms, 0.66 ms) include QNPU overhead, so they slightly overstate pure QDevice time. |
| A12 | Scheduling decisions, context switches and issuing an entanglement request take no time. Time is continuous; the 10 μs tick is ignored. | — | Each is well below the millisecond scale of blocks and bins. |
| A13 | Each program has at most one subroutine in flight. The CNPU sends the next one only after it gets the previous result back. | — | p. 326: the QNPU "must wait until the CNPU sends the next subroutine for P". |
| A14 | If no qubit is free when the network process runs, it gives up that bin. | — | Cannot happen with one qubit and the Scenario A programs. Matters for Scenario B. |
| A15 | One pair of CNPU–QNPU latencies is used for every program: 0.31 ms towards the QNPU (shown only for the server) and 0.20 ms back (the client's value; the server's is 0.30). | `cnpu_to_qnpu_ms` (0.31), `qnpu_to_cnpu_ms` (0.20) | Fig. 4d. The server's live time comes out 0.1 ms shorter than in the figure. |
| A16 | A program that starts a new iteration while no CNPU thread is working or queued first waits an exponentially distributed time. The wait does not occupy a worker. | `idle_restart_ms` (15.0, fitted) | Not in the paper. See below. |
| A17 | Each piece of CNPU work is hit by a spike with a fixed probability. | `spike_prob` (0.02), `spike_ms` (10.0) | The paper discarded 2% of DQC runs because of CNPU latency spikes. A lone server program in the simulator then misses its deadline in about 2–3% of iterations. The spike length is a placeholder. |
| A18 | Scenario B gives the node one qubit per server program plus one for local blocks. | `qubits` (set to N + 1 by the experiment script) | A what-if choice. The paper's nodes have one qubit. |
| A19 | The server waits a fixed time for the client's message δ. | `await_delta_ms` (0.88) | Fig. 4d. The client is not simulated in Scenario B. |

## A5: CNPU model

Each program has its own CNPU thread. Between two subroutines of the same program the thread does:

1. Receive the result: QNPU → CNPU latency (`qnpu_to_cnpu_ms`).
2. Classical work, e.g. computing δ for a DQC-client (`client_compute_ms`).
3. Prepare the next subroutine (`prepare_ms`, or `server_prepare_ms` for S2).
4. Send it: CNPU → QNPU latency (`cnpu_to_qnpu_ms`).

The two latencies run in parallel for all programs. Steps 2 and 3 need one of `cnpu_workers` shared workers. The default of 1 reflects that all program threads live in one Python process, where the interpreter lock lets only one thread run Python code at a time (Methods, "Scheduler implementations").

Work times are lognormal with the given mean and coefficient of variation `cnpu_cv`, plus the spikes of A17.

**Why a shared worker:** with ten programs the paper's utilization levels off near 0.53. If the QNPU were the bottleneck, local blocks would fill almost all of the idle time and utilization would go well above that. So the CNPU must be what limits the rate of subroutines, and one worker with a prepare time of about 4 ms gives that ceiling.

## A16: idle restart delay

A shared worker alone cannot explain the left side of Fig. 5d. The ten bars imply that the whole experiment takes about 2,000 ms with 2 programs and only about 1,400 ms with 4, although 4 programs do twice the work. Without multitasking, one LGT and one DQC program together need about 3,700 ms, which is over 20 ms per subroutine. Something makes the CNPU slow when few programs are active, and fast when many are. The paper reports the same thing from the QNPU's side: waits for the next subroutine of up to 150 ms with two programs, and up to 8 ms with more, "as there are more CNPU processes independently submitting subroutines" (p. 327).

The paper does not say what causes this. A16 is the simplest rule found that reproduces it: a delay at the start of an iteration, paid only when the CNPU is otherwise idle. It is applied only between iterations, because Fig. 4d shows no such delay between S1 and S2 of a lone server program.

This is the weakest part of the model. The mechanism is a guess, and its one parameter is fitted. What can be said for it is in [calibration.md](calibration.md): two fitted numbers reproduce ten bars.

## Changes from the original plan

- A3 is now backed by the paper text, not just assumed.
- The utilization definition is settled. Entanglement windows are subtracted from T_total (Methods), so A2 does not compete with A5 when fitting Fig. 5d.
- A5 changed from "a single shared server with a calibrated mean" to latencies in parallel, a shared worker and the idle restart delay of A16.
- A10–A19 are new.

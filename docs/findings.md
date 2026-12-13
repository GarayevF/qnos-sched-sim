# Findings

All numbers are means over 30 seeds. Per-run data is in `results/e*.csv`, means with 95% confidence intervals in `results/e*_summary.csv`. Reproduce with `python scripts/experiments.py` and `python scripts/plots.py`.

## E1: the baseline matches the paper's utilization curve

With two fitted CNPU parameters the simulator reproduces the ten utilization bars of Fig. 5d with a root-mean-square error of 0.015. Two further statistics from the paper, not used in the fit, are matched only in trend. Details: [calibration.md](calibration.md).

## E2: time-bin-aware admission removes late starts (Scenario A)

| Programs | 2 | 4 | 6 | 8 | 10 |
|---|---|---|---|---|---|
| Late network starts, baseline | 12% | 27% | 35% | 39% | 39% |
| Late network starts, time-bin | 0% | 0.9% | 1.5% | 1.6% | 1.8% |
| Utilization, baseline | 0.155 | 0.390 | 0.509 | 0.549 | 0.561 |
| Utilization, time-bin | 0.153 | 0.381 | 0.526 | 0.575 | 0.601 |
| Local wait p95 (ms), baseline | 6.6 | 11.9 | 14.6 | 16.9 | 17.9 |
| Local wait p95 (ms), time-bin | 8.7 | 16.0 | 21.4 | 27.1 | 30.9 |

- Late starts almost disappear. The few that remain come from client blocks that already hold an entangled qubit; those are always admitted.
- Utilization does not drop. At 2 and 4 programs the difference is inside the confidence intervals; from 6 programs on it is 2–4 points higher, because entanglement windows start on time and fail less often (29.8 failed windows per run instead of 33.1 at 6 programs).
- The cost is paid by local blocks. Their 95th-percentile wait grows by 33% to 72%.
- "Hold" and "fit" give identical results. Every block that admission can stop in Scenario A is a 2.4 ms local block, so there is never a shorter one to run instead.

H1 (fewer late starts at a small cost in utilization) holds for late starts. The expected utilization cost did not appear; the cost is waiting time of local work.

## E3: coherence deadlines (Scenario B)

Deadline miss rate, N server and N local programs, N + 1 qubits, live budget 8.95 ms:

| Programs | 2 | 4 | 6 | 8 | 10 |
|---|---|---|---|---|---|
| **One CNPU worker (calibrated)** | | | | | |
| P0 baseline | 8% | 56% | 71% | 75% | 78% |
| P1b time-bin | 9% | 57% | 73% | 77% | 80% |
| P2 EDF | 5% | 44% | 70% | 79% | 82% |
| P3 hybrid | 4% | 39% | 69% | 81% | 85% |
| P3 + protect | 4% | 34% | 64% | 72% | 75% |
| **Two CNPU workers** | | | | | |
| P0 baseline | 3% | 29% | 50% | 56% | 57% |
| P1b time-bin | 3% | 33% | 55% | 68% | 75% |
| P2 EDF | 2% | 9% | 19% | 26% | 30% |
| P3 hybrid | 2% | 5% | 10% | 13% | 15% |
| P3 + protect | 2% | 3% | 5% | 7% | 8% |

- **With the calibrated CNPU, the scheduler is not the bottleneck.** Mean live time grows from 6 ms to 29 ms as programs are added, because S2 has to queue for the single CNPU worker behind the other programs' work. EDF and the hybrid help at 2 and 4 programs (56% → 39% at 4). From 6 programs on no policy brings the miss rate under 60%.
- **EDF gets worse than the baseline under overload** (8 and 10 programs, one worker), although it still shortens the mean live time. It serves the qubit with the earliest deadline first, and under overload that is one that has already missed.
- **With a second CNPU worker the policies decide the outcome.** At 6 programs the miss rate falls from 50% (baseline) to 19% (EDF), 10% (hybrid) and 5% (hybrid + protect). Utilization rises at the same time (0.52 → 0.60 for the hybrid).
- **Time-bin admission alone does not help coherence**, and with two workers it makes misses worse (57% → 75% at 10 programs). A likely reason is that held-back local blocks bunch up after the entanglement window and get in front of S2 blocks in the FCFS queue. This was not checked in the traces.
- **Holding the network process back for a live qubit** ("protect") gives the lowest miss rates. Its price is more late network starts (35% instead of 10% for the plain hybrid at 10 programs, two workers) and more failed windows (69 instead of 49 per run).
- **Local work pays.** With two workers and 10 programs the mean wait of a local block is 9.5 ms under the baseline and 20.8 ms under the hybrid.

Sweeps at 6 programs, one CNPU worker:

| Miss rate | T_coh 5 ms | 13 ms | 30 ms | cv 0.1 | cv 0.3 | cv 0.6 |
|---|---|---|---|---|---|---|
| P0 baseline | 100% | 71% | 37% | 71% | 71% | 71% |
| P2 EDF | 100% | 70% | 23% | 71% | 70% | 68% |
| P3 hybrid | 100% | 69% | 18% | 71% | 69% | 67% |
| P3 + protect | 100% | 64% | 11% | 65% | 64% | 61% |

- Coherence time matters most. At 5 ms nothing can be saved, at 30 ms the hybrid halves the misses and "protect" cuts them to under a third.
- CNPU jitter has almost no effect here. Queueing for the CNPU dominates the live time, not the variation of a single work item.

H2 (EDF lowers the miss rate) holds at light load and whenever the CNPU is not the bottleneck. It fails under overload with the calibrated CNPU. H3 (the hybrid keeps the utilization gain and achieves both reductions) holds with two CNPU workers and, for late starts and utilization, everywhere. For deadline misses with the calibrated CNPU it holds only up to 4 programs.

## Caveats

- The CNPU model is inferred, not measured ([calibration.md](calibration.md)). The E3 conclusions depend on it more than on anything else, which is why E3 is shown for one and for two workers.
- Scenario B goes beyond the paper's hardware, which has one qubit per node.
- The entanglement time (exponential, mean 5 ms) is a placeholder. A different value would change how often windows fail and how long they block the processor.
- The remote node is always ready. In reality its own scheduling would add delay.

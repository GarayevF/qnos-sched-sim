# Baseline validation and calibration

The baseline scheduler (P0) is run on Scenario A and compared with the scaling experiment of the paper (Fig. 5d): N LGT-like and N DQC-client-like programs on the client node, N = 1…5, with and without multitasking.

## What was fitted

Two parameters of the CNPU model have no value in the paper and were fitted:

| Parameter | Meaning | Fitted value |
|---|---|---|
| `prepare_ms` | mean CNPU time to prepare a subroutine (A5) | 4.0 ms |
| `idle_restart_ms` | mean delay before an iteration that starts on an idle CNPU (A16) | 15.0 ms |

`scripts/calibrate.py` runs a grid of 4 × 6 value pairs, 10 seeds each, and picks the pair with the lowest root-mean-square error against the ten bars read off Fig. 5d. The grid is coarse on purpose (0.5 ms and 2 ms steps). The neighbouring pairs (4.0, 13) and (4.0, 17) give errors of 0.018 and 0.016, so the fit is not sharp, and nothing finer was tried. The full grid is in `results/calibration.csv`.

Everything else keeps its value from [params.md](params.md) or its placeholder from [assumptions.md](assumptions.md). `entanglement_mean_ms` was left at 5 ms. It has little effect on utilization because entanglement windows are removed from the total time.

## Result

Mean of 30 seeds (`results/e1_summary.csv`, `results/fig_validation.png`). The 95% confidence half-width is at most 0.011.

| Programs on client (2N) | 2 | 4 | 6 | 8 | 10 |
|---|---|---|---|---|---|
| Multitasking, paper | 0.14 | 0.40 | 0.51 | 0.52 | 0.53 |
| Multitasking, simulator | 0.155 | 0.390 | 0.509 | 0.549 | 0.561 |
| No multitasking, paper | 0.086 | 0.073 | 0.076 | 0.071 | 0.077 |
| No multitasking, simulator | 0.074 | 0.074 | 0.073 | 0.073 | 0.074 |

Root-mean-square error over the ten values: 0.015.

Against the four criteria set before the fit:

1. Without multitasking, utilization is low and flat. **Met.**
2. With multitasking, it rises steeply from 2 to 6 programs and levels off near 0.5. **Met**, though the simulator keeps rising slightly (0.56 at 10 programs, paper 0.53).
3. Local blocks are interleaved between network blocks, more of them as N grows. **Partly met**, see below.
4. The late-start case appears in the trace. **Met**: `results/gantt_baseline.png` shows a local block that starts at 58.2 ms, runs past the bin start at 60 ms and delays the network process by 0.6 ms. Between 12% (2 programs) and 39% (10 programs) of network-process starts are late, by 1.2–1.3 ms on average.

## Independent checks

The paper gives two more statistics for the same experiment. They were not used in the fit.

| | N = 1 | N = 2 | N = 3 | N = 4 | N = 5 |
|---|---|---|---|---|---|
| Another process runs while a DQC process waits, paper | 56% | 81% | 99% | 99% | 99% |
| Same, simulator | 32% | 61% | 77% | 85% | 88% |
| LGT blocks between DQC blocks, paper | 0.83 | | | | 1.65 |
| Same, simulator | 1.50 | 1.67 | 1.67 | 1.67 | 1.67 |

The trend of the first statistic is right, but the simulator is 11 to 24 points too low everywhere. The second matches at N = 5 and is far off at N = 1. In the paper's N = 1 run the DQC program evidently got through its iterations faster than the LGT program; in the simulator both pay the same CNPU delays, so LGT blocks pile up between DQC blocks. One prepare time for all block types is too simple, but a third fitted parameter was not added just to repair this.

## What this means for the results

The simulator reproduces the utilization curve and the late-start behaviour. It does not reproduce the fine structure of which block runs when at low load. Results for 2 programs should be read with that in mind. The CNPU model as a whole (A5, A16) is an inference from ten bars and two sentences of the paper, not a measured fact.

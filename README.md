# qsched: scheduling on a QNodeOS quantum network node

A discrete-event simulator (Python, SimPy) of one quantum network node running QNodeOS (Delle Donne et al., *Nature* 639, 2025). It reproduces the paper's baseline scheduler, checks it against the paper's measurements, and compares it with three scheduling policies that take network time bins and qubit coherence deadlines into account.

## What is in here

| Policy | Name on the command line | Idea |
|---|---|---|
| P0 | `baseline` | the paper's scheduler: network process first, user processes first-come-first-served, no preemption |
| P1a / P1b | `timebin_hold` / `timebin_fit` | do not start a block that would run into a time bin with a pending entanglement request |
| P2 | `edf` | earliest deadline first on the qubits that are being kept alive |
| P3 | `hybrid` | P2 order with P1b admission |
| P3+ | `hybrid_protect` | P3, and the network process waits while a live qubit could expire during its window |

Two scenarios: **A**, a client-like node with one qubit (the paper's multitasking experiment), and **B**, a server-like node with several qubits, which goes beyond the paper's hardware.

Main results, in short ([docs/findings.md](docs/findings.md) has the numbers):

- The baseline reproduces the paper's utilization curve (Fig. 5d) with two fitted parameters.
- Time-bin-aware admission removes almost all late starts of the network process without lowering utilization. Local blocks wait longer.
- With the CNPU as slow as the paper's, most deadline misses come from queueing in the CNPU, and no scheduler on the QNPU fixes that beyond 4 programs. With a second CNPU worker, the hybrid cuts the miss rate from 50% to 10% at 6 programs.

## Setup

```
python -m venv .venv
.venv\Scripts\activate          # Windows; on Linux/macOS: source .venv/bin/activate
pip install -e .[dev]
```

## Run

One run, with its metrics printed:

```
python -m qsched.run --local 1 --client 1 --seed 1
python -m qsched.run --local 3 --client 0 --server 3 --qubits 4 --scheduler hybrid
python -m qsched.run --no-multitasking
```

A Gantt chart of a run:

```
python -m qsched.run --log results/trace_baseline.csv
python scripts/gantt.py results/trace_baseline.csv --start 40 --end 80 --out results/gantt_baseline.png
```

The experiments and figures (about a minute):

```
python scripts/experiments.py        # results/e1.csv, e2.csv, e3.csv; 30 seeds per configuration
python scripts/plots.py              # results/fig_*.png and results/e*_summary.csv
python scripts/calibrate.py          # the parameter fit, results/calibration.csv
```

`--help` on any of them lists the options. Every run is determined by its seed and configuration.

## Test

```
pytest
```

The tests are small cases with fixed entanglement times, where every timestamp can be worked out by hand.

## Layout

```
src/qsched/
  config.py       all parameters of a run
  model.py        the QNPU: processes, network process, dispatcher, event log
  cnpu.py         CNPU delay model
  workloads.py    the three program types and how a scenario is started
  schedulers.py   the policies
  metrics.py      metrics computed from the event log
  run.py          command line for a single run
scripts/          calibration, experiments, plots, Gantt chart
tests/
results/          CSV files and figures
report/           the report and slides
```

## Documentation

- [docs/params.md](docs/params.md): values taken from the paper, with where each one comes from
- [docs/assumptions.md](docs/assumptions.md): everything the paper does not settle
- [docs/design.md](docs/design.md): entities, events, process states and the policies
- [docs/calibration.md](docs/calibration.md): how the baseline was fitted and how well it matches
- [docs/findings.md](docs/findings.md): results of the experiments

## Limits

This is a simulation. Nothing here was run on QNodeOS or on quantum hardware. The CNPU delay model is inferred from the paper's figures, and several parameters are assumed or fitted; they are listed in docs/assumptions.md.

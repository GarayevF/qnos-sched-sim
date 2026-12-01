# qsched: scheduling on a QNodeOS quantum network node

A discrete-event simulator (Python, SimPy) of one quantum network node running QNodeOS (Delle Donne et al., *Nature* 639, 2025). It reproduces the paper's baseline scheduler and will be used to test coherence- and time-bin-aware scheduling policies.

Status: Milestone 1 in progress. The core simulator and the baseline scheduler work. The simulator is not calibrated against the paper yet, so its utilization numbers are not meaningful.

## Setup

```
python -m venv .venv
.venv\Scripts\activate          # Windows; on Linux/macOS: source .venv/bin/activate
pip install -e .[dev]
```

## Run

```
python -m qsched.run --local 1 --client 1 --seed 1 --log results/trace_1x1.csv
python scripts/gantt.py results/trace_1x1.csv --start 0 --end 120 --out results/gantt_1x1.png
```

`python -m qsched.run --help` lists the options.

## Test

```
pytest
```

## Documentation

- [docs/params.md](docs/params.md): values taken from the paper, with where each one comes from
- [docs/assumptions.md](docs/assumptions.md): everything the paper does not settle
- [docs/design.md](docs/design.md): entities, events, process states and the baseline scheduler

"""Draw a Gantt chart of one run from its event log CSV.

    python scripts/gantt.py results/trace_1x1.csv --start 0 --end 120 --out results/gantt.png
"""

import argparse
import csv

import matplotlib.pyplot as plt

COLORS = {"local": "#4c9a5f", "client": "#e8912d", "server": "#b0509e", "network": "#3b6fb6"}


def load(path):
    with open(path, newline="") as f:
        return [
            {**row, "start_ms": float(row["start_ms"]), "end_ms": float(row["end_ms"])}
            for row in csv.DictReader(f)
        ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("trace")
    parser.add_argument("--start", type=float, default=0.0, help="ms")
    parser.add_argument("--end", type=float, default=100.0, help="ms")
    parser.add_argument("--bin-ms", type=float, default=10.0)
    parser.add_argument("--out", default="results/gantt.png")
    args = parser.parse_args()

    rows = [r for r in load(args.trace) if r["end_ms"] >= args.start and r["start_ms"] <= args.end]
    names = sorted({r["process"] for r in rows}, key=lambda name: (name != "network", name))

    fig, ax = plt.subplots(figsize=(12, 0.6 * len(names) + 1.5))
    for r in rows:
        y = names.index(r["process"])
        color = next(c for prefix, c in COLORS.items() if r["process"].startswith(prefix))
        width = r["end_ms"] - r["start_ms"]
        if r["kind"] == "block":
            ax.broken_barh([(r["start_ms"], width)], (y - 0.35, 0.7), color=color)
        elif r["kind"] == "entangle":
            failed = r["success"] == "False"
            ax.broken_barh(
                [(r["start_ms"], width)],
                (y - 0.35, 0.7),
                facecolor="white" if failed else color,
                edgecolor=color,
                hatch="//" if failed else None,
            )
            if r["start_ms"] > float(r["bin_start_ms"]):
                ax.plot(r["start_ms"], y - 0.45, marker="v", color="red", markersize=6)
        elif r["kind"] == "request":
            ax.plot(r["start_ms"], y, marker="|", color="black", markersize=14, markeredgewidth=2)
        elif r["kind"] == "bin_skipped":
            ax.plot(r["start_ms"], y, marker="x", color="red", markersize=8)

    first_bin = int(args.start // args.bin_ms)
    last_bin = int(args.end // args.bin_ms) + 1
    for k in range(first_bin, last_bin):
        ax.axvline(k * args.bin_ms, color="grey", linestyle=":", linewidth=0.8)

    ax.set_yticks(range(len(names)), names)
    ax.invert_yaxis()
    ax.set_xlim(args.start, args.end)
    ax.set_xlabel("time (ms); dotted lines are bin starts, red triangle = late network start, | = request")
    fig.savefig(args.out, dpi=150, bbox_inches="tight")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()

"""Draw the report figures from the experiment CSVs and write summary tables.

    python scripts/plots.py

Reads results/e1.csv, e2.csv, e3.csv. Writes results/fig_*.png and
results/e*_summary.csv (mean and 95% confidence half-width per configuration).
"""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

# label, colour, marker; a policy keeps its colour and marker in every figure
POLICIES = {
    "baseline": ("P0 baseline", "#257de0", "o"),
    "timebin_hold": ("P1a time-bin, hold", "#f47230", "s"),
    "timebin_fit": ("P1b time-bin, fit", "#f47230", "s"),
    "edf": ("P2 EDF", "#00b894", "^"),
    "hybrid": ("P3 hybrid", "#f2a600", "D"),
    "hybrid_protect": ("P3 hybrid + protect", "#ee7fac", "v"),
}
# docs/params.md, read off Fig. 5d
PAPER = {True: [0.14, 0.40, 0.51, 0.52, 0.53], False: [0.086, 0.073, 0.076, 0.071, 0.077]}
LIVE_BUDGET_MS = 8.95


def summary(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Mean and 95% confidence half-width (normal approximation) of every metric."""
    metrics = df.drop(columns=by + ["seed"]).select_dtypes("number").columns
    grouped = df.groupby(by)[list(metrics)]
    ci = (1.96 * grouped.sem()).add_suffix("_ci")
    return grouped.mean().join(ci).reset_index()


def draw(ax, table: pd.DataFrame, x: str, metric: str, scheduler: str, **style):
    label, color, marker = POLICIES[scheduler]
    rows = table[table.scheduler == scheduler].sort_values(x)
    style = {"markersize": 6, "linewidth": 2, **style}
    ax.errorbar(
        rows[x], rows[metric], yerr=rows[f"{metric}_ci"],
        label=label, color=color, marker=marker, capsize=3, **style,
    )  # fmt: skip


def finish(fig, axes, path: Path):
    for ax in axes:
        ax.grid(axis="y", color="#e4e4e4", linewidth=0.8)
        ax.spines[["top", "right"]].set_visible(False)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=len(labels), frameon=False, bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(path, dpi=200)
    plt.close(fig)
    print(f"wrote {path}")


def validation(e1: pd.DataFrame, out: Path):
    table = summary(e1, ["scheduler", "programs", "multitasking"])
    fig, ax = plt.subplots(figsize=(6, 3.8))
    for multitasking, label, color, marker in ((True, "multitasking", "#257de0", "o"), (False, "no multitasking", "#f47230", "s")):
        rows = table[table.multitasking == multitasking].sort_values("programs")
        ax.errorbar(
            rows.programs, rows.utilization, yerr=rows.utilization_ci,
            label=f"simulator, {label}", color=color, marker=marker, markersize=6, linewidth=2, capsize=3,
        )  # fmt: skip
        ax.plot(
            rows.programs, PAPER[multitasking], linestyle="none", marker=marker, markersize=10,
            markerfacecolor="none", markeredgecolor="#333333", label=f"paper Fig. 5d, {label}",
        )  # fmt: skip
    ax.set_xlabel("programs on the client node")
    ax.set_ylabel("device utilization")
    ax.set_xticks(sorted(table.programs.unique()))
    ax.set_ylim(0, 0.65)
    ax.grid(axis="y", color="#e4e4e4", linewidth=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=8, loc="center right")
    fig.tight_layout()
    fig.savefig(out / "fig_validation.png", dpi=200)
    plt.close(fig)
    print(f"wrote {out / 'fig_validation.png'}")


def timebin(e2: pd.DataFrame, out: Path):
    table = summary(e2, ["scheduler", "programs"])
    panels = [
        ("late_share", "share of network-process starts that are late"),
        ("utilization", "device utilization"),
        ("local_wait_p95_ms", "local block wait, 95th percentile (ms)"),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.8))
    for ax, (metric, title) in zip(axes, panels):
        draw(ax, table, "programs", metric, "baseline")
        draw(ax, table, "programs", metric, "timebin_hold")
        # Fit gives the same numbers as hold here; hollow markers show both.
        draw(ax, table, "programs", metric, "timebin_fit", linewidth=0, elinewidth=1, markerfacecolor="none", markersize=11)
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("programs on the node")
        ax.set_xticks(sorted(table.programs.unique()))
        ax.set_ylim(bottom=0)
    finish(fig, axes, out / "fig_timebin.png")


E3_POLICIES = ["baseline", "timebin_fit", "edf", "hybrid", "hybrid_protect"]


def coherence(table: pd.DataFrame, out: Path):
    programs = table[table.sweep == "programs"]
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), sharex=True)
    for row, workers in zip(axes, (1, 2)):
        rows = programs[programs.cnpu_workers == workers]
        name = "one CNPU worker (calibrated)" if workers == 1 else "two CNPU workers"
        for ax, metric, title in zip(row, ("miss_rate", "live_mean_ms"), ("deadline miss rate", "mean qubit live time (ms)")):
            for scheduler in E3_POLICIES:
                draw(ax, rows, "programs", metric, scheduler)
            ax.set_title(f"{title}, {name}", fontsize=10)
            ax.set_xticks(sorted(rows.programs.unique()))
            ax.set_ylim(bottom=0)
        row[1].axhline(LIVE_BUDGET_MS, color="#666666", linestyle=":", linewidth=1.2)
        row[1].annotate("live budget 8.95 ms", (2, LIVE_BUDGET_MS), textcoords="offset points", xytext=(0, 4), fontsize=8)
    for ax in axes[1]:
        ax.set_xlabel("programs on the node")
    finish(fig, list(axes.flat), out / "fig_coherence.png")


def sweeps(table: pd.DataFrame, out: Path):
    # The default point (N = 3, 13 ms, cv 0.3, one worker) comes from the programs sweep.
    default = table[(table.sweep == "programs") & (table.programs == 6) & (table.cnpu_workers == 1)]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
    for ax, sweep, x, label in (
        (axes[0], "t_coh", "t_coh_ms", "coherence time T_coh (ms); live budget scales with it"),
        (axes[1], "jitter", "cnpu_cv", "CNPU work time variation (cv)"),
    ):
        rows = pd.concat([default, table[table.sweep == sweep]])
        for scheduler in E3_POLICIES:
            draw(ax, rows, x, "miss_rate", scheduler)
        ax.set_xlabel(label)
        ax.set_xticks(sorted(rows[x].unique()))
        ax.set_ylim(0, 1.05)
    axes[0].set_ylabel("deadline miss rate")
    finish(fig, axes, out / "fig_sweeps.png")


def costs(table: pd.DataFrame, out: Path):
    programs = table[(table.sweep == "programs") & (table.cnpu_workers == 2)]
    panels = [
        ("utilization", "device utilization"),
        ("late_share", "share of late network-process starts"),
        ("server_per_s", "server iterations per second"),
        ("local_wait_mean_ms", "mean local block wait (ms)"),
    ]
    fig, axes = plt.subplots(1, 4, figsize=(15, 3.8))
    for ax, (metric, title) in zip(axes, panels):
        for scheduler in E3_POLICIES:
            draw(ax, programs, "programs", metric, scheduler)
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("programs on the node")
        ax.set_xticks(sorted(programs.programs.unique()))
        ax.set_ylim(bottom=0)
    finish(fig, axes, out / "fig_costs.png")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default="results")
    out = Path(parser.parse_args().results)

    e1 = pd.read_csv(out / "e1.csv")
    summary(e1, ["scheduler", "programs", "multitasking"]).to_csv(out / "e1_summary.csv", index=False)
    validation(e1, out)

    e2 = pd.read_csv(out / "e2.csv")
    summary(e2, ["scheduler", "programs"]).to_csv(out / "e2_summary.csv", index=False)
    timebin(e2, out)

    e3 = pd.read_csv(out / "e3.csv")
    table = summary(e3, ["scheduler", "sweep", "programs", "t_coh_ms", "cnpu_cv", "cnpu_workers"])
    table.to_csv(out / "e3_summary.csv", index=False)
    coherence(table, out)
    sweeps(table, out)
    costs(table, out)


if __name__ == "__main__":
    main()

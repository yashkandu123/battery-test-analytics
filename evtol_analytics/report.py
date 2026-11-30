"""Command line entry point:  python -m evtol_analytics data/VAH01.csv [...]"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from .loader import load_cycling, load_impedance  # noqa: E402
from .metrics import capacity_fade, summarise_cell  # noqa: E402


def analyse(path: Path, out_dir: Path) -> tuple[dict, pd.DataFrame, pd.DataFrame | None]:
    frame = load_cycling(path)
    summary = summarise_cell(frame)
    fade = capacity_fade(summary)
    cell = path.stem
    impedance_path = path.with_name(f"{cell}_impedance.csv")
    impedance = load_impedance(impedance_path) if impedance_path.exists() else None
    out_dir.mkdir(parents=True, exist_ok=True)
    summary.to_csv(out_dir / f"{cell}_cycles.csv", index=False, float_format="%.5g")
    fade.to_csv(out_dir / f"{cell}_capacity_tests.csv", index=False, float_format="%.5g")

    missions = summary[summary["kind"] == "mission"]
    figure, axes = plt.subplots(3, 1, figsize=(8, 9), sharex=True)
    panels = (
        (fade, "capacity_ah", "Capacity test (Ah)"),
        (missions, "peak_temperature_c", "Peak mission temperature (degC)"),
    )
    for axis, (table, column, label) in zip(axes, panels):
        if not table.empty:
            axis.plot(table["block"], table[column], ".", markersize=4)
        axis.set_ylabel(label)
    # Resistance values taken over different intervals are drawn as separate series.
    intervals = missions["step_interval_s"].round()
    for interval, group in missions.groupby(intervals):
        axes[2].plot(group["block"], group["step_resistance_ohm"], ".", markersize=4,
                     label=f"{interval:.0f} s interval")
    axes[2].set_ylabel("Apparent step resistance (ohm)")
    if axes[2].get_legend_handles_labels()[0]:
        axes[2].legend()
    for axis in axes:
        axis.grid(True, alpha=0.3)
    axes[-1].set_xlabel("Cycle block")
    axes[0].set_title(cell)
    figure.tight_layout()
    figure.savefig(out_dir / f"{cell}_trends.png", dpi=130)
    plt.close(figure)

    def first_last(table, column):
        values = table[column].dropna()
        if values.empty:
            return float("nan"), float("nan")
        return float(values.iloc[0]), float(values.iloc[-1])

    first_ah, last_ah = first_last(fade, "capacity_ah")
    overview = {
        "cell": cell,
        "blocks": int(summary["block"].nunique()),
        "missions": len(missions),
        "missions_ended_at_voltage_limit":
            int(missions["ended_at_voltage_limit"].eq(True).sum()),
        "capacity_tests": len(fade),
        "first_capacity_ah": first_ah,
        "last_capacity_ah": last_ah,
        "last_soh": last_ah / first_ah,
        "median_mission_duration_s": missions["duration_s"].median(),
        "max_temperature_c": missions["peak_temperature_c"].max(),
        "max_abs_counter_difference_pct": summary["counter_difference_pct"].abs().max(),
        "flagged_blocks": int(summary.loc[summary["quality_flags"] != "", "block"].nunique()),
        "dropped_rows": frame.attrs["dropped_rows"],
    }
    if impedance is not None:
        overview["resistance_tests"] = len(impedance)
        for column, name in (("20%_1_second", "r_20dod_1s"), ("20%_30_second", "r_20dod_30s"),
                             ("60%_1_second", "r_60dod_1s"), ("60%_30_second", "r_60dod_30s")):
            overview[f"{name}_first"], overview[f"{name}_last"] = first_last(impedance, column)
    for interval, group in missions.groupby(missions["step_interval_s"].round()):
        name = f"step_r_{interval:.0f}s"
        steps = group["step_resistance_ohm"]
        overview[f"{name}_missions"] = len(steps)
        overview[f"{name}_blocks"] = f"{group['block'].min()}-{group['block'].max()}"
        overview[f"{name}_first50_median"] = steps.head(50).median()
        overview[f"{name}_last50_median"] = steps.tail(50).median()
    return overview, fade.assign(cell=cell), impedance


def comparison_plot(results: list, path: Path) -> None:
    figure, axes = plt.subplots(2, 1, figsize=(8, 7))
    for overview, fade, impedance in results:
        name = overview["cell"]
        if not fade.empty:
            axes[0].plot(fade["block"], 100 * fade["soh"], "o-", markersize=3, label=name)
        if impedance is not None:
            axes[1].plot(impedance["cycle numbers"], impedance["20%_1_second"], "o-",
                         markersize=3, label=name)
    axes[0].set_ylabel("State of health (%)")
    axes[0].set_xlabel("Cycle block")
    axes[1].set_ylabel("Supplied resistance, 20 % DOD, 1 s")
    axes[1].set_xlabel("Cycle number in resistance file")
    for axis in axes:
        axis.grid(True, alpha=0.3)
        if axis.get_legend_handles_labels()[0]:
            axis.legend()
    figure.tight_layout()
    figure.savefig(path, dpi=130)
    plt.close(figure)


def to_markdown(overviews: list[dict]) -> str:
    """One row per quantity and one column per cell."""
    keys = [k for k in dict.fromkeys(k for o in overviews for k in o) if k != "cell"]
    # Keep the per-interval resistance rows together, ordered by interval.
    steps = [k for k in keys if k.startswith("step_r_")]
    keys = [k for k in keys if k not in steps]
    keys += sorted(steps, key=lambda k: int(k.split("_")[2].rstrip("s")))

    def text(value):
        return f"{value:.4g}" if isinstance(value, float) else str(value)

    lines = ["# Overview", "",
             "| Quantity | " + " | ".join(o["cell"] for o in overviews) + " |",
             "|" + "---|" * (len(overviews) + 1)]
    lines += [f"| {key} | " + " | ".join(text(o.get(key, "-")) for o in overviews) + " |"
              for key in keys]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path, help="cycling CSV files, one per cell")
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args(argv)
    results = []
    for path in args.files:
        if path.stem.endswith("_impedance"):
            continue
        result = analyse(path, args.out)
        results.append(result)
        overview = result[0]
        print(f"{overview['cell']}: {overview['missions']} missions, "
              f"{overview['capacity_tests']} capacity tests")
    if results:
        overviews = [r[0] for r in results]
        (args.out / "overview.md").write_text(to_markdown(overviews), encoding="utf-8")
        comparison_plot(results, args.out / "comparison.png")

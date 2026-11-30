"""Command line entry point:  python -m evtol_analytics data/VAH01.csv [...]"""
from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from .loader import load_cycling  # noqa: E402
from .metrics import capacity_fade, summarise_cell  # noqa: E402


def analyse(path: Path, out_dir: Path) -> tuple[str, dict]:
    frame = load_cycling(path)
    summary = summarise_cell(frame)
    fade = capacity_fade(summary)
    cell = path.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    summary.to_csv(out_dir / f"{cell}_cycles.csv", index=False, float_format="%.5g")
    fade.to_csv(out_dir / f"{cell}_capacity_tests.csv", index=False, float_format="%.5g")

    missions = summary[summary["kind"] == "mission"]
    figure, axes = plt.subplots(3, 1, figsize=(8, 9))
    panels = (
        (fade, "capacity_ah", "Capacity test (Ah)"),
        (missions, "peak_temperature_c", "Peak mission temperature (degC)"),
        (missions, "step_resistance_ohm", "Apparent step resistance (ohm)"),
    )
    for axis, (table, column, label) in zip(axes, panels):
        if not table.empty:
            axis.plot(table["block"], table[column], ".", markersize=4)
        axis.set_ylabel(label)
        axis.grid(True, alpha=0.3)
    axes[-1].set_xlabel("Cycle block")
    axes[0].set_title(cell)
    figure.tight_layout()
    figure.savefig(out_dir / f"{cell}_trends.png", dpi=130)
    plt.close(figure)

    overview = {
        "cell": cell,
        "blocks": len(summary),
        "missions": len(missions),
        "capacity_tests": len(fade),
        "first_capacity_ah": fade["capacity_ah"].iloc[0] if len(fade) else float("nan"),
        "last_capacity_ah": fade["capacity_ah"].iloc[-1] if len(fade) else float("nan"),
        "max_temperature_c": missions["peak_temperature_c"].max(),
        "flagged_blocks": int((summary["quality_flags"] != "").sum()),
        "dropped_rows": frame.attrs["dropped_rows"],
    }
    return cell, overview


def to_markdown(overviews: list[dict]) -> str:
    table = pd.DataFrame(overviews)
    header = "| " + " | ".join(table.columns) + " |"
    rule = "|" + "---|" * len(table.columns)
    rows = [
        "| " + " | ".join(f"{v:.3f}" if isinstance(v, float) else str(v) for v in row) + " |"
        for row in table.itertuples(index=False, name=None)
    ]
    return "\n".join(["# Overview", "", header, rule, *rows]) + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path, help="cycling CSV files, one per cell")
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args(argv)
    overviews = []
    for path in args.files:
        if path.stem.endswith("_impedance"):
            continue
        cell, overview = analyse(path, args.out)
        overviews.append(overview)
        print(f"{cell}: {overview['missions']} missions, "
              f"{overview['capacity_tests']} capacity tests")
    if overviews:
        (args.out / "overview.md").write_text(to_markdown(overviews), encoding="utf-8")

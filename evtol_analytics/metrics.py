"""Per-cycle metrics: missions, capacity tests, resistance and data quality."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .loader import discharge_segments

MISSION_MIN_PEAK_A = 2.5
CAPACITY_TEST_CURRENT_A = (0.4, 0.8)   # C/5 of a 3 Ah cell is 0.6 A
CAPACITY_TEST_MIN_DURATION_S = 3600.0
STEP_DROP_FRACTION = 0.4
STEP_WINDOW_S = 0.9              # compare samples about one second apart
VOLTAGE_LIMIT_V = 2.505          # discharge stopped at the 2.5 V limit
STEP_MAX_GAP_S = 15.0
VOLTAGE_RANGE_V = (2.0, 4.35)
MAX_SAMPLE_GAP_S = 600.0


def integrate(values: np.ndarray, time_s: np.ndarray) -> float:
    """Trapezoidal integral over unevenly spaced samples."""
    return float(np.sum((values[1:] + values[:-1]) * np.diff(time_s)) / 2.0)


def segment_summary(segment: pd.DataFrame) -> dict:
    time = segment["time_s"].to_numpy(float)
    current = -segment["I_mA"].to_numpy(float) / 1000.0        # positive = discharge
    voltage = segment["Ecell_V"].to_numpy(float)
    temperature = segment["Temperature__C"].to_numpy(float)
    capacity = integrate(current, time) / 3600.0
    difference = float("nan")
    if "QDischarge_mA_h" in segment:
        counter = segment["QDischarge_mA_h"].to_numpy(float)
        span = (np.nanmax(counter) - np.nanmin(counter)) / 1000.0
        if span > 0:
            difference = float((capacity - span) / span * 100.0)
    return {
        "duration_s": float(time[-1] - time[0]),
        "capacity_ah": capacity,
        "counter_difference_pct": difference,
        "energy_wh": integrate(current * voltage, time) / 3600.0,
        "median_current_a": float(np.median(current)),
        "peak_current_a": float(current.max()),
        "min_voltage_v": float(voltage.min()),
        "start_temperature_c": float(temperature[0]),
        "peak_temperature_c": float(temperature.max()),
    }


def classify(summary: dict) -> str:
    low, high = CAPACITY_TEST_CURRENT_A
    if (low <= summary["median_current_a"] <= high
            and summary["duration_s"] >= CAPACITY_TEST_MIN_DURATION_S):
        return "capacity_test"
    if summary["peak_current_a"] >= MISSION_MIN_PEAK_A:
        return "mission"
    return "other"


def step_response(segment: pd.DataFrame) -> tuple[float, float]:
    """Apparent resistance at the largest current drop (take-off to cruise).

    Each sample is compared with the first sample at least STEP_WINDOW_S later, so a
    drop recorded over two samples is still measured as one step.
    Returns (resistance in ohm, time between the two samples in s), where
    R = voltage rise / current drop. The value includes whatever relaxation happens
    within that interval, so values with different intervals are not comparable.
    """
    nothing = (float("nan"), float("nan"))
    time = segment["time_s"].to_numpy(float)
    current = -segment["I_mA"].to_numpy(float) / 1000.0
    voltage = segment["Ecell_V"].to_numpy(float)
    later = np.searchsorted(time, time + STEP_WINDOW_S, side="left")
    start = np.flatnonzero(later < time.size)
    if start.size == 0:
        return nothing
    end = later[start]
    interval = time[end] - time[start]
    drops = np.where(interval <= STEP_MAX_GAP_S, current[start] - current[end], -np.inf)
    best = int(np.argmax(drops))
    i, j, drop = start[best], end[best], drops[best]
    if not np.isfinite(drop) or drop <= 0 or drop < STEP_DROP_FRACTION * current[i]:
        return nothing
    return float((voltage[j] - voltage[i]) / drop), float(interval[best])


def quality_flags(block: pd.DataFrame) -> list[str]:
    flags = []
    gaps = np.diff(block["time_s"].to_numpy(float))
    if (gaps < 0).any():
        flags.append("time goes backwards")
    if (gaps > MAX_SAMPLE_GAP_S).any():
        flags.append("sample gap")
    low, high = VOLTAGE_RANGE_V
    if ((block["Ecell_V"] < low) | (block["Ecell_V"] > high)).any():
        flags.append("voltage out of range")
    return flags


def summarise_cell(frame: pd.DataFrame) -> pd.DataFrame:
    """One row per mission or capacity-test discharge.

    A block with neither gets a single row, so that no block disappears silently.
    """
    rows = []
    for number, block in frame.groupby("block", sort=True):
        base = {"block": int(number), "cycle_number": int(block["cycleNumber"].iloc[0]),
                "quality_flags": "; ".join(quality_flags(block))}
        found = []
        for segment in discharge_segments(block):
            summary = segment_summary(segment)
            kind = classify(summary)
            if kind == "other":
                continue
            row = {**base, **summary, "kind": kind,
                   "temperature_rise_k":
                       summary["peak_temperature_c"] - summary["start_temperature_c"]}
            if kind == "mission":
                row["step_resistance_ohm"], row["step_interval_s"] = step_response(segment)
                row["ended_at_voltage_limit"] = summary["min_voltage_v"] <= VOLTAGE_LIMIT_V
            found.append(row)
        rows += found or [{**base, "kind": "no_test_or_mission"}]
    columns = ["block", "cycle_number", "kind", "duration_s", "capacity_ah",
               "counter_difference_pct", "energy_wh", "median_current_a", "peak_current_a",
               "min_voltage_v", "start_temperature_c", "peak_temperature_c",
               "temperature_rise_k", "step_resistance_ohm", "step_interval_s",
               "ended_at_voltage_limit", "quality_flags"]
    return pd.DataFrame(rows).reindex(columns=columns)


def capacity_fade(summary: pd.DataFrame) -> pd.DataFrame:
    """Capacity tests with state of health relative to the first one."""
    tests = summary.loc[summary["kind"] == "capacity_test",
                        ["block", "cycle_number", "capacity_ah", "quality_flags"]].copy()
    if not tests.empty:
        tests["soh"] = tests["capacity_ah"] / tests["capacity_ah"].iloc[0]
    return tests.reset_index(drop=True)

"""Per-cycle metrics: missions, capacity tests, resistance and data quality."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .loader import discharge_segments

MISSION_MIN_PEAK_A = 2.5
CAPACITY_TEST_CURRENT_A = (0.4, 0.8)   # C/5 of a 3 Ah cell is 0.6 A
CAPACITY_TEST_MIN_DURATION_S = 3600.0
STEP_DROP_FRACTION = 0.4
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
    return {
        "duration_s": float(time[-1] - time[0]),
        "capacity_ah": integrate(current, time) / 3600.0,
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


def step_resistance_ohm(segment: pd.DataFrame) -> float:
    """Apparent resistance from the largest current drop (take-off to cruise).

    R = voltage rise / current drop, using the last sample before the drop and the
    next sample. It includes whatever relaxation happens between those samples, so
    compare it between cycles with similar sampling, not with datasheet values.
    """
    time = segment["time_s"].to_numpy(float)
    current = -segment["I_mA"].to_numpy(float) / 1000.0
    voltage = segment["Ecell_V"].to_numpy(float)
    drops = current[:-1] - current[1:]
    if drops.size == 0:
        return float("nan")
    i = int(np.argmax(drops))
    if drops[i] < STEP_DROP_FRACTION * current[i] or time[i + 1] - time[i] > STEP_MAX_GAP_S:
        return float("nan")
    return float((voltage[i + 1] - voltage[i]) / drops[i])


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
    """One row per block, describing its main discharge segment."""
    rows = []
    for number, block in frame.groupby("block", sort=True):
        row = {"block": int(number), "cycle_number": int(block["cycleNumber"].iloc[0]),
               "kind": "no_discharge", "quality_flags": "; ".join(quality_flags(block))}
        segments = discharge_segments(block)
        if segments:
            summaries = [segment_summary(s) for s in segments]
            kinds = [classify(s) for s in summaries]
            # A capacity test takes priority; otherwise use the largest discharge.
            tests = [i for i, k in enumerate(kinds) if k == "capacity_test"]
            index = tests[0] if tests else max(
                range(len(summaries)), key=lambda i: summaries[i]["capacity_ah"])
            row.update(summaries[index])
            row["kind"] = kinds[index]
            row["temperature_rise_k"] = row["peak_temperature_c"] - row["start_temperature_c"]
            if row["kind"] == "mission":
                row["step_resistance_ohm"] = step_resistance_ohm(segments[index])
        rows.append(row)
    columns = ["block", "cycle_number", "kind", "duration_s", "capacity_ah", "energy_wh",
               "median_current_a", "peak_current_a", "min_voltage_v", "start_temperature_c",
               "peak_temperature_c", "temperature_rise_k", "step_resistance_ohm",
               "quality_flags"]
    return pd.DataFrame(rows).reindex(columns=columns)


def capacity_fade(summary: pd.DataFrame) -> pd.DataFrame:
    """Capacity tests with state of health relative to the first one."""
    tests = summary.loc[summary["kind"] == "capacity_test",
                        ["block", "cycle_number", "capacity_ah", "quality_flags"]].copy()
    if not tests.empty:
        tests["soh"] = tests["capacity_ah"] / tests["capacity_ah"].iloc[0]
    return tests.reset_index(drop=True)

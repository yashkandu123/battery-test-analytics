"""Read cycling files and split them into cycle blocks and discharge segments."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

REQUIRED = ("time_s", "Ecell_V", "I_mA", "Temperature__C", "cycleNumber")
DISCHARGE_THRESHOLD_MA = 20.0   # below the C/50 (60 mA) pause inside capacity tests


def load_cycling(path: str | Path) -> pd.DataFrame:
    """Load one cell's cycling CSV and add a running block number.

    A new block starts whenever cycleNumber changes. Blocks stay unique even if
    the recorded cycle number resets or repeats.
    """
    frame = pd.read_csv(path, skipinitialspace=True)
    frame.columns = [c.strip() for c in frame.columns]
    missing = [c for c in REQUIRED if c not in frame.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}; found {list(frame.columns)}")
    frame = frame[list(REQUIRED)].apply(pd.to_numeric, errors="coerce")
    bad = frame.isna().any(axis=1)
    frame = frame.loc[~bad].reset_index(drop=True)
    frame["block"] = (frame["cycleNumber"] != frame["cycleNumber"].shift()).cumsum()
    frame.attrs["dropped_rows"] = int(bad.sum())
    return frame


def discharge_segments(block: pd.DataFrame) -> list[pd.DataFrame]:
    """Contiguous runs of discharge current (negative sign) inside one block."""
    discharging = (block["I_mA"] < -DISCHARGE_THRESHOLD_MA).to_numpy()
    if not discharging.any():
        return []
    edges = np.flatnonzero(np.diff(np.r_[False, discharging, False].astype(int)))
    return [block.iloc[a:b] for a, b in zip(edges[::2], edges[1::2]) if b - a > 1]

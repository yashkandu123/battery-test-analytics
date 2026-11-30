"""Small artificial data in the dataset's column format. Not measurement data."""
import numpy as np
import pandas as pd

OCV = 3.8
RESISTANCE = 0.03


def phase(start, duration, current_a, temperature=(25.0, 25.0), step=1.0):
    time = np.arange(start, start + duration + step / 2, step)
    return pd.DataFrame({
        "time_s": time,
        "Ecell_V": OCV + current_a * RESISTANCE,
        "I_mA": current_a * 1000.0,
        "Temperature__C": np.linspace(*temperature, time.size),
    })


def mission(start, cycle):
    parts = [phase(start, 75, -15.0, (25, 45)), phase(start + 76, 800, -4.5, (45, 40)),
             phase(start + 877, 105, -15.0, (40, 60)), phase(start + 983, 60, 0.0, (60, 30))]
    return pd.concat(parts).assign(cycleNumber=cycle)


def capacity_test(start, cycle, hours=5.0):
    return phase(start, hours * 3600, -0.6, step=10.0).assign(cycleNumber=cycle)


def cell_file(path):
    parts = [capacity_test(0, 0, 5.0), mission(20000, 1), mission(21100, 2),
             capacity_test(22200, 3, 4.5)]
    pd.concat(parts, ignore_index=True).to_csv(path, index=False)
    return path

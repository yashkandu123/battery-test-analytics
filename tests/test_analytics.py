import numpy as np
import pandas as pd
import pytest

from evtol_analytics.loader import discharge_segments, load_cycling
from evtol_analytics.metrics import capacity_fade, integrate, quality_flags, summarise_cell
from evtol_analytics.report import main

from .synthetic import RESISTANCE, cell_file


@pytest.fixture()
def path(tmp_path):
    return cell_file(tmp_path / "SYN01.csv")


@pytest.fixture()
def summary(path):
    return summarise_cell(load_cycling(path))


def test_integral_handles_uneven_spacing():
    time = np.array([0.0, 1.0, 4.0, 10.0])
    assert integrate(2 * time, time) == pytest.approx(100.0)


def test_missing_column_is_reported(tmp_path):
    bad = tmp_path / "bad.csv"
    pd.DataFrame({"time_s": [0]}).to_csv(bad, index=False)
    with pytest.raises(ValueError, match="missing columns"):
        load_cycling(bad)


def test_repeated_cycle_numbers_give_separate_blocks(tmp_path):
    file = tmp_path / "reset.csv"
    pd.DataFrame({"time_s": range(6), "Ecell_V": 3.7, "I_mA": 0, "Temperature__C": 25,
                  "cycleNumber": [0, 0, 1, 1, 0, 0]}).to_csv(file, index=False)
    assert load_cycling(file)["block"].nunique() == 3


def test_low_current_pause_does_not_split_a_capacity_test():
    block = pd.DataFrame({"I_mA": [-600, -600, -60, -60, -600, -600]})
    assert len(discharge_segments(block)) == 1


def test_blocks_are_classified(summary):
    assert list(summary["kind"]) == ["capacity_test", "mission", "mission", "capacity_test"]


def test_capacity_and_state_of_health(summary):
    fade = capacity_fade(summary)
    assert fade["capacity_ah"].tolist() == pytest.approx([3.0, 2.7])
    assert fade["soh"].tolist() == pytest.approx([1.0, 0.9])


def test_mission_capacity_matches_phase_charge(summary):
    mission = summary[summary["kind"] == "mission"].iloc[0]
    # 15 A x (75 + 105) s + 4.5 A x 800 s; one-second transitions add under 1 %.
    assert mission["capacity_ah"] == pytest.approx((15 * 180 + 4.5 * 800) / 3600, rel=0.01)
    assert mission["peak_temperature_c"] == 60
    assert mission["temperature_rise_k"] == 35


def test_step_resistance_recovers_known_value(summary):
    values = summary.loc[summary["kind"] == "mission", "step_resistance_ohm"]
    assert values.tolist() == pytest.approx([RESISTANCE, RESISTANCE])


def test_quality_flags():
    block = pd.DataFrame({"time_s": [0, 2000, 1999], "Ecell_V": [3.7, 5.0, 3.7]})
    assert quality_flags(block) == ["time goes backwards", "sample gap",
                                    "voltage out of range"]


def test_command_line_writes_outputs(path, tmp_path):
    out = tmp_path / "out"
    main([str(path), "--out", str(out)])
    for name in ("SYN01_cycles.csv", "SYN01_capacity_tests.csv", "SYN01_trends.png",
                 "overview.md"):
        assert (out / name).stat().st_size > 0

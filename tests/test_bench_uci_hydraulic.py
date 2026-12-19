"""Focused tests for the UCI hydraulic benchmark's input validation."""
import importlib.util
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).parents[1] / "benchmarks" / "bench_uci_hydraulic.py"
SPEC = importlib.util.spec_from_file_location("bench_uci_hydraulic", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)


@pytest.mark.parametrize("value, expected", [
    ("0.001,0.01,0.05", (0.001, 0.01, 0.05)),
    ("1", (1.0,)),
])
def test_parse_tolerance_fractions_accepts_valid_values(value, expected):
    assert MODULE.parse_tolerance_fractions(value) == expected


@pytest.mark.parametrize("value", ["", "0", "-0.1", "1.01", "nan", "inf", "abc", "0.1,"])
def test_parse_tolerance_fractions_rejects_invalid_values(value):
    with pytest.raises(MODULE.argparse.ArgumentTypeError):
        MODULE.parse_tolerance_fractions(value)


def test_parse_cycles_rejects_out_of_range_indices():
    with pytest.raises(MODULE.argparse.ArgumentTypeError):
        MODULE.parse_cycles("2205")


def test_native_sample_rates_match_documented_widths():
    assert MODULE.SAMPLE_RATES_HZ == {60: 1, 600: 10, 6000: 100}



def test_channel_units_and_physical_quantities_cover_every_channel():
    assert set(MODULE.CHANNEL_UNITS) == set(MODULE.CHANNEL_WIDTHS)
    assert set(MODULE.CHANNEL_PHYSICAL_QUANTITIES) == set(MODULE.CHANNEL_WIDTHS)
    assert MODULE.CHANNEL_UNITS["PS1"] == "bar"
    assert MODULE.CHANNEL_UNITS["EPS1"] == "W"
    assert MODULE.CHANNEL_UNITS["FS1"] == "l/min"
    assert MODULE.CHANNEL_UNITS["TS1"] == "°C"
    assert MODULE.CHANNEL_UNITS["VS1"] == "mm/s"

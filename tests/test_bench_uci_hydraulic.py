"""Focused tests for the UCI hydraulic benchmark's input validation."""
import importlib.util
import zipfile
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



def _small_archive(path, *, ce=b"1.0\t2.0\n", cp=b"3.0\t4.0\t5.0\n"):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("CE.txt", ce)
        archive.writestr("CP.txt", cp)
        archive.writestr("profile.txt", "1 2 3 4 5\n")
        archive.writestr("description.txt", "test fixture")
        archive.writestr("documentation.txt", "test fixture")


def _configure_small_archive(monkeypatch):
    monkeypatch.setattr(MODULE, "CYCLE_COUNT", 1)
    monkeypatch.setattr(MODULE, "CHANNEL_WIDTHS", {"CE": 2, "CP": 3})
    monkeypatch.setattr(MODULE, "SAMPLE_RATES_HZ", {2: 1, 3: 1})
    monkeypatch.setattr(MODULE, "CHANNEL_PHYSICAL_QUANTITIES", {
        "CE": "Cooling efficiency", "CP": "Cooling power",
    })
    monkeypatch.setattr(MODULE, "CHANNEL_UNITS", {"CE": "%", "CP": "kW"})


def test_load_selected_cycles_accepts_valid_native_width_archive(tmp_path, monkeypatch):
    _configure_small_archive(monkeypatch)
    path = tmp_path / "valid.zip"
    _small_archive(path)

    with zipfile.ZipFile(path) as archive:
        profile, data, audit = MODULE.load_selected_cycles(archive, (0,))

    assert profile == [(1, 2, 3, 4, 5)]
    assert data == {"CE": {0: [1.0, 2.0]}, "CP": {0: [3.0, 4.0, 5.0]}}
    assert audit["CE"]["sampling_rate_hz"] == 1
    assert audit["CP"]["unit"] == "kW"


def test_load_selected_cycles_rejects_wrong_native_width(tmp_path, monkeypatch):
    _configure_small_archive(monkeypatch)
    path = tmp_path / "wrong-width.zip"
    _small_archive(path, ce=b"1.0\t2.0\t3.0\n")

    with zipfile.ZipFile(path) as archive:
        with pytest.raises(ValueError, match="width 3 != expected 2"):
            MODULE.load_selected_cycles(archive, (0,))


def test_load_selected_cycles_rejects_non_finite_selected_values(tmp_path, monkeypatch):
    _configure_small_archive(monkeypatch)
    path = tmp_path / "non-finite.zip"
    _small_archive(path, ce=b"1.0\tnan\n")

    with zipfile.ZipFile(path) as archive:
        with pytest.raises(ValueError, match="non-finite"):
            MODULE.load_selected_cycles(archive, (0,))


def test_load_selected_cycles_rejects_empty_channel_file_cleanly(tmp_path, monkeypatch):
    _configure_small_archive(monkeypatch)
    path = tmp_path / "empty.zip"
    _small_archive(path, ce=b"")

    with zipfile.ZipFile(path) as archive:
        with pytest.raises(ValueError, match="row count 0 != expected 1"):
            MODULE.load_selected_cycles(archive, (0,))



def test_summarize_rows_reports_aggregate_size_and_channel_counts():
    base = {
        "tolerance_fraction_of_sampled_channel_range": 0.01,
        "samplesieve_verified": True,
        "gorilla_encode_median_ms": 1.0,
        "chimp_encode_median_ms": 0.2,
        "chimp128_encode_median_ms": 0.1,
        "samplesieve_encode_median_ms": 2.0,
    }
    rows = [
        {
            **base, "channel": "A", "zlib_raw_bytes": 100, "zlib_samplesieve_bytes": 90,
            "zlib_framed_raw_bytes": 110, "zlib_framed_gorilla_bytes": 90,
            "zlib_framed_chimp_bytes": 80, "zlib_framed_chimp128_bytes": 75,
            "zlib_framed_samplesieve_bytes": 100,
        },
        {
            **base, "channel": "A", "zlib_raw_bytes": 100, "zlib_samplesieve_bytes": 110,
            "zlib_framed_raw_bytes": 110, "zlib_framed_gorilla_bytes": 90,
            "zlib_framed_chimp_bytes": 80, "zlib_framed_chimp128_bytes": 75,
            "zlib_framed_samplesieve_bytes": 120,
        },
        {
            **base, "channel": "B", "zlib_raw_bytes": 100, "zlib_samplesieve_bytes": 60,
            "zlib_framed_raw_bytes": 110, "zlib_framed_gorilla_bytes": 100,
            "zlib_framed_chimp_bytes": 90, "zlib_framed_chimp128_bytes": 85,
            "zlib_framed_samplesieve_bytes": 70,
        },
    ]

    summary = MODULE.summarize_rows(rows)["0.01"]

    assert summary["result_rows"] == 3
    assert summary["verified_rows"] == 3
    assert summary["all_sampled_point_checks_passed"] is True
    assert summary["zlib_raw_bytes_total"] == 300
    assert summary["zlib_samplesieve_container_bytes_total"] == 260
    assert summary["zlib_samplesieve_size_change_percent"] == pytest.approx(-13.333333)
    assert summary["channels_with_smaller_samplesieve_output"] == 1
    assert summary["channels_with_equal_output"] == 1
    assert summary["channels_with_larger_samplesieve_output"] == 0
    assert summary["common_header_framed_record_bytes_total"] == {
        "raw": 330, "gorilla": 280, "chimp": 250,
        "chimp128": 235, "samplesieve": 290,
    }
    assert summary["common_header_framed_channel_comparison_vs_raw"]["samplesieve"] == {
        "smaller_than_raw_channels": 1,
        "equal_to_raw_channels": 1,
        "larger_than_raw_channels": 0,
    }

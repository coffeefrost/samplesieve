import csv
import io
import sys
from zipfile import ZipFile

from benchmarks.audit_care_recordings import audit_recordings, main


def _write_table(zipped, path, columns, rows):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter=";")
    writer.writerow(columns)
    writer.writerows(rows)
    zipped.writestr(path, stream.getvalue())


def _make_archive(path):
    members = []
    with ZipFile(path, "w") as zipped:
        for farm in ("A", "B", "C"):
            prefix = f"CARE_To_Compare/Wind Farm {farm}/"
            asset_column = "asset" if farm == "A" else "asset_id"
            _write_table(
                zipped,
                prefix + "event_info.csv",
                ["event_id", asset_column, "event_label", "event_start", "event_end"],
                [["0", "1", "normal", "2023-01-01", "2023-01-02"]],
            )
            _write_table(
                zipped,
                prefix + "feature_description.csv",
                ["sensor_name", "statistics_type", "description", "unit", "is_angle", "is_counter"],
                [["power", "average", "Power", "kW", "false", "false"]],
            )
            recording = prefix + "datasets/0.csv"
            rows = [
                ["2023-01-01T00:00:00", "1", "0", "train", "0", "10.5"],
                ["2023-01-01T00:10:00", "1", "1", "train", "0", ""],
                ["2023-01-01T00:20:00", "1", "2", "test", "2", "nan"],
            ]
            _write_table(
                zipped,
                recording,
                ["time_stamp", "asset_id", "id", "train_test", "status_type_id", "power_avg"],
                rows,
            )
            members.extend([
                prefix + "event_info.csv",
                prefix + "feature_description.csv",
                recording,
            ])
    return members


def test_streaming_audit_counts_rows_missing_values_and_metadata(tmp_path):
    archive = tmp_path / "care.zip"
    members = _make_archive(archive)

    report = audit_recordings(archive, expected_files=members)

    assert report["recording_count"] == 3
    assert report["total_rows"] == 9
    for farm in ("A", "B", "C"):
        details = report["farms"][farm]
        assert details["total_rows"] == 3
        recording = details["recordings"][0]
        assert recording["timestamp_parse_errors"] == 0
        assert recording["duplicate_timestamps"] == 0
        assert recording["nonmonotonic_timestamp_steps"] == 0
        assert recording["positive_timestamp_delta_seconds"] == {"600": 2}
        assert recording["average_channel_missing_cells"] == {"power_avg": 1}
        assert recording["average_channel_nonfinite_cells"] == {"power_avg": 1}
        assert recording["train_test_counts"] == {"test": 1, "train": 2}
        assert recording["train_test_transition_count"] == 1
        assert recording["id_value_counts"] == {"0": 1, "1": 1, "2": 1}
        assert recording["status_type_id_counts"] == {"0": 2, "2": 1}
        assert recording["asset_id_counts"] == {"1": 3}


def test_streaming_audit_flags_duplicate_and_out_of_order_timestamps(tmp_path):
    archive = tmp_path / "care.zip"
    members = _make_archive(archive)
    rewritten = tmp_path / "rewritten.zip"
    with ZipFile(archive) as source, ZipFile(rewritten, "w") as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename.endswith("datasets/0.csv") and "Wind Farm A" in item.filename:
                data = data.replace(
                    b"2023-01-01T00:20:00",
                    b"2023-01-01T00:00:00",
                )
            target.writestr(item.filename, data)

    report = audit_recordings(rewritten, expected_files=members)
    recording = report["farms"]["A"]["recordings"][0]
    assert recording["duplicate_timestamps"] == 1
    assert recording["nonmonotonic_timestamp_steps"] == 1


def test_streaming_audit_counts_timestamp_parse_errors(tmp_path):
    archive = tmp_path / "care.zip"
    members = _make_archive(archive)
    rewritten = tmp_path / "rewritten.zip"
    with ZipFile(archive) as source, ZipFile(rewritten, "w") as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename.endswith("datasets/0.csv") and "Wind Farm B" in item.filename:
                data = data.replace(b"2023-01-01T00:10:00", b"not-a-timestamp")
            target.writestr(item.filename, data)

    report = audit_recordings(rewritten, expected_files=members)
    assert report["farms"]["B"]["recordings"][0]["timestamp_parse_errors"] == 1



def test_streaming_audit_reports_malformed_short_rows(tmp_path):
    archive = tmp_path / "care.zip"
    members = _make_archive(archive)
    rewritten = tmp_path / "rewritten.zip"
    with ZipFile(archive) as source, ZipFile(rewritten, "w") as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename.endswith("datasets/0.csv") and "Wind Farm C" in item.filename:
                data += b"2023-01-01T00:30:00;1;3;test;0\n"
            target.writestr(item.filename, data)

    report = audit_recordings(rewritten, expected_files=members)
    recording = report["farms"]["C"]["recordings"][0]
    assert recording["row_count"] == 4
    assert recording["malformed_rows"] == 1



def test_streaming_audit_separates_nonnumeric_from_missing_and_nonfinite(tmp_path):
    archive = tmp_path / "care.zip"
    members = _make_archive(archive)
    rewritten = tmp_path / "rewritten.zip"
    with ZipFile(archive) as source, ZipFile(rewritten, "w") as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename.endswith("datasets/0.csv") and "Wind Farm B" in item.filename:
                data = data.replace(b";10.5\r\n", b";not-a-number\r\n")
            target.writestr(item.filename, data)

    report = audit_recordings(rewritten, expected_files=members)
    recording = report["farms"]["B"]["recordings"][0]
    assert recording["average_channel_missing_cells"] == {"power_avg": 1}
    assert recording["average_channel_nonnumeric_cells"] == {"power_avg": 1}
    assert recording["average_channel_nonfinite_cells"] == {"power_avg": 1}


def test_cli_writes_report_and_exits_cleanly_for_valid_archive(tmp_path, monkeypatch, capsys):
    archive = tmp_path / "care.zip"
    _make_archive(archive)
    output = tmp_path / "report.json"
    monkeypatch.setattr(sys, "argv", ["audit_care_recordings", "--archive", str(archive), "--output", str(output)])

    main()

    assert output.exists()
    assert '"recording_count": 3' in output.read_text(encoding="utf-8")
    assert '"recording_count": 3' in capsys.readouterr().out

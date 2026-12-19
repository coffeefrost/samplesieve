import csv
from zipfile import ZipFile

import pytest

from benchmarks.inspect_care_schema import inspect_archive


def write_table(zipped, path, columns, rows):
    import io

    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter=";")
    writer.writerow(columns)
    writer.writerows(rows)
    zipped.writestr(path, stream.getvalue())


def make_fixture_archive(path):
    members = []
    with ZipFile(path, "w") as zipped:
        for farm in ("A", "B", "C"):
            prefix = f"CARE_To_Compare/Wind Farm {farm}/"
            event_asset = "asset" if farm == "A" else "asset_id"
            write_table(
                zipped,
                prefix + "event_info.csv",
                ["event_id", event_asset, "event_label", "event_start", "event_end"],
                [["0", "1", "anomaly", "2023-01-01 00:00:00", "2023-01-02 00:00:00"]],
            )
            write_table(
                zipped,
                prefix + "feature_description.csv",
                ["sensor_name", "statistics_type", "description", "unit", "is_angle", "is_counter"],
                [["sensor_0", "average", "Temperature", "C", "false", "false"],
                 ["sensor_1", "maximum,minimum", "Power", "kW", "false", "false"]],
            )
            recording = prefix + "datasets/0.csv"
            write_table(
                zipped,
                recording,
                ["time_stamp", "asset_id", "id", "train_test", "status_type_id", "sensor_0_avg", "sensor_1_max"],
                [],
            )
            members.extend([
                prefix + "event_info.csv",
                prefix + "feature_description.csv",
                recording,
            ])
    return members


def test_inspector_reports_event_labels_and_avg_header_match(tmp_path):
    archive = tmp_path / "care.zip"
    members = make_fixture_archive(archive)

    report = inspect_archive(archive, expected_files=members)

    assert report["recording_count"] == 3
    assert report["validation_errors"] == []
    assert report["farm_count"] == 3
    for farm in ("A", "B", "C"):
        details = report["farms"][farm]
        assert details["event_table"]["event_label_counts"] == {"anomaly": 1}
        assert details["feature_description"]["average_sensor_names"] == ["sensor_0"]
        assert details["recording_headers"][0]["average_channel_count"] == 1
        assert details["recording_headers"][0]["average_feature_header_match"] is True
        assert details["all_recordings_have_required_metadata_columns"] is True


def test_inspector_reports_mismatched_avg_feature_header(tmp_path):
    archive = tmp_path / "care.zip"
    members = make_fixture_archive(archive)
    rewritten = tmp_path / "rewritten.zip"
    with ZipFile(archive) as source, ZipFile(rewritten, "w") as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename.endswith("datasets/0.csv"):
                data = data.replace(b"sensor_0_avg", b"sensor_9_avg")
            target.writestr(item.filename, data)

    report = inspect_archive(rewritten, expected_files=members)
    assert report["farms"]["A"]["all_recording_headers_match_average_feature_metadata"] is False
    assert report["farms"]["A"]["recording_headers"][0]["missing_average_headers"] == ["sensor_0_avg"]
    assert report["farms"]["A"]["recording_headers"][0]["unlisted_average_headers"] == ["sensor_9_avg"]


def test_inspector_rejects_duplicate_recording_headers(tmp_path):
    archive = tmp_path / "care.zip"
    with ZipFile(archive, "w") as zipped:
        for farm in ("A", "B", "C"):
            prefix = f"CARE_To_Compare/Wind Farm {farm}/"
            write_table(zipped, prefix + "event_info.csv", ["event_id", "event_label"], [["0", "normal"]])
            write_table(zipped, prefix + "feature_description.csv", ["sensor_name", "statistics_type"], [["sensor_0", "average"]])
            zipped.writestr(
                prefix + "datasets/0.csv",
                "time_stamp;asset_id;id;train_test;status_type_id;sensor_0_avg;sensor_0_avg\n",
            )
    members = [
        f"CARE_To_Compare/Wind Farm {farm}/{name}"
        for farm in ("A", "B", "C")
        for name in ("event_info.csv", "feature_description.csv", "datasets/0.csv")
    ]
    with pytest.raises(ValueError, match="duplicate recording header"):
        inspect_archive(archive, expected_files=members)


def test_inspector_rejects_missing_or_unexpected_archive_members(tmp_path):
    archive = tmp_path / "care.zip"
    members = make_fixture_archive(archive)
    with pytest.raises(ValueError, match="inventory mismatch"):
        inspect_archive(archive, expected_files=members[:-1])



def test_inspector_flags_event_recording_coverage_mismatch(tmp_path):
    archive = tmp_path / "care.zip"
    members = make_fixture_archive(archive)
    rewritten = tmp_path / "rewritten.zip"
    with ZipFile(archive) as source, ZipFile(rewritten, "w") as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename.endswith("event_info.csv") and "Wind Farm A" in item.filename:
                data = data.replace(b"event_id;asset;event_label", b"event_id;asset;event_label")
                data = data.replace(b"0;1;anomaly", b"99;1;anomaly")
            target.writestr(item.filename, data)

    report = inspect_archive(rewritten, expected_files=members)
    assert report["validation_error_count"] == 1
    error = report["validation_errors"][0]
    assert error["check"] == "event_recording_coverage"
    assert error["event_ids_without_recording"] == ["99"]
    assert error["recordings_without_event_row"] == ["0"]


def test_inspector_rejects_duplicate_event_ids(tmp_path):
    archive = tmp_path / "care.zip"
    members = make_fixture_archive(archive)
    rewritten = tmp_path / "rewritten.zip"
    with ZipFile(archive) as source, ZipFile(rewritten, "w") as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename.endswith("event_info.csv") and "Wind Farm A" in item.filename:
                data = data.replace(
                    b"0;1;anomaly;2023-01-01 00:00:00;2023-01-02 00:00:00",
                    b"0;1;anomaly;2023-01-01 00:00:00;2023-01-02 00:00:00\\n"
                    b"0;2;normal;2023-01-03 00:00:00;2023-01-04 00:00:00",
                )
            target.writestr(item.filename, data)

    with pytest.raises(ValueError, match="duplicate event_id"):
        inspect_archive(rewritten, expected_files=members)


def test_inspector_flags_unexpected_event_label(tmp_path):
    archive = tmp_path / "care.zip"
    members = make_fixture_archive(archive)
    rewritten = tmp_path / "rewritten.zip"
    with ZipFile(archive) as source, ZipFile(rewritten, "w") as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename.endswith("event_info.csv") and "Wind Farm A" in item.filename:
                data = data.replace(b";anomaly;", b";fault;")
            target.writestr(item.filename, data)

    report = inspect_archive(rewritten, expected_files=members)
    assert report["validation_errors"][0]["check"] == "event_label_values"
    assert report["validation_errors"][0]["unexpected_values"] == ["fault"]

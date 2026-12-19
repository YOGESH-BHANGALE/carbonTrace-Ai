"""Canonical CSV validation tests: duplicates, negatives, bad units, gaps, missing thermal streams."""
import pytest

from app.validation import ValidationError, parse_canonical_csv

HEADER = "timestamp_utc,line_id,batch_id,recipe,main_kw,gas_kwh_lhv,mixer_steam_kg,pasteurizer_steam_kg,good_units_delta\n"


def test_reject_duplicate_timestamp_within_line():
    csv_text = HEADER + (
        "2026-12-19T06:00:00Z,L1,B001,milk_A,18,0.05,0.01,0.05,0\n"
        "2026-12-19T06:00:00Z,L1,B001,milk_A,19,0.05,0.01,0.05,1\n"
    )
    with pytest.raises(ValidationError) as exc:
        parse_canonical_csv(csv_text)
    assert "duplicate timestamp" in str(exc.value).lower()


def test_reject_negative_readings_and_bad_units():
    neg = HEADER + "2026-12-19T06:00:00Z,L1,B001,milk_A,-5,0.05,0.01,0.05,0\n"
    with pytest.raises(ValidationError):
        parse_canonical_csv(neg)

    bad_units = HEADER + "2026-12-19T06:00:00Z,L1,B001,milk_A,10,0.05,0.01,0.05,1.5\n"
    with pytest.raises(ValidationError):
        parse_canonical_csv(bad_units)

    neg_units = HEADER + "2026-12-19T06:00:00Z,L1,B001,milk_A,10,0.05,0.01,0.05,-2\n"
    with pytest.raises(ValidationError):
        parse_canonical_csv(neg_units)


def test_flag_gap_without_extending_preceding_power():
    csv_text = HEADER + (
        "2026-12-19T06:00:00Z,L1,B001,milk_A,18,0.05,0.01,0.05,0\n"
        "2026-12-19T06:00:10Z,L1,B001,milk_A,20,0.05,0.01,0.05,1\n"
    )
    ds = parse_canonical_csv(csv_text)
    assert ds.has_gaps is True
    assert ds.gap_count == 1
    assert ds.gap_details[0]["missing_seconds"] == pytest.approx(9.0)
    # Critical: dt_s must NOT be 10.0! Power must NOT be extended across the gap.
    assert ds.rows[1]["dt_s"] == pytest.approx(1.0)
    assert ds.rows[1]["is_gap_before"] is True
    assert ds.coverage_status == "incomplete"


def test_missing_thermal_stream_marks_incomplete():
    csv_text = HEADER + (
        "2026-12-19T06:00:00Z,L1,B001,milk_A,18,0.05,,0.05,0\n"
        "2026-12-19T06:00:01Z,L1,B001,milk_A,18,0.05,0.01,0.05,1\n"
    )
    ds = parse_canonical_csv(csv_text)
    assert ds.missing_thermal_count == 1
    assert ds.rows[0]["mixer_steam_kg"] is None
    assert ds.coverage_status == "incomplete"

"""Canonical CSV ingestion and strict validation without forward-filling across gaps."""
from __future__ import annotations

import csv
import io
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

REQUIRED_COLUMNS = [
    "timestamp_utc",
    "line_id",
    "batch_id",
    "recipe",
    "main_kw",
    "gas_kwh_lhv",
    "mixer_steam_kg",
    "pasteurizer_steam_kg",
    "good_units_delta",
]


class ValidationError(ValueError):
    """Raised when canonical CSV data violates hard integrity rules."""

    def __init__(self, message: str, errors: Optional[List[Dict[str, Any]]] = None):
        super().__init__(message)
        self.errors = errors or []


@dataclass
class ValidatedDataset:
    rows: List[Dict[str, Any]]
    line_id: str
    batch_id: str
    recipe: str
    has_gaps: bool
    gap_count: int
    gap_details: List[Dict[str, Any]] = field(default_factory=list)
    missing_thermal_count: int = 0
    coverage_status: str = "full"
    warnings: List[str] = field(default_factory=list)


def _parse_utc(ts: str) -> datetime:
    cleaned = ts.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _parse_optional_non_negative_float(raw: Any, col: str, row_num: int) -> Tuple[Optional[float], Optional[str]]:
    if raw is None or str(raw).strip() == "":
        return None, None
    try:
        val = float(str(raw).strip())
    except ValueError:
        return None, f"Row {row_num}: '{col}' must be numeric, got '{raw}'."
    if not math.isfinite(val):
        return None, f"Row {row_num}: '{col}' must be finite, got '{raw}'."
    if val < 0:
        return None, f"Row {row_num}: '{col}' cannot be negative ({val})."
    return val, None


def _parse_non_negative_int(raw: Any, col: str, row_num: int) -> Tuple[int, Optional[str]]:
    if raw is None or str(raw).strip() == "":
        return 0, f"Row {row_num}: '{col}' is required."
    s = str(raw).strip()
    try:
        fval = float(s)
    except ValueError:
        return 0, f"Row {row_num}: '{col}' must be an integer, got '{raw}'."
    if not math.isfinite(fval) or fval != int(fval):
        return 0, f"Row {row_num}: '{col}' must be a whole integer, got '{raw}'."
    ival = int(fval)
    if ival < 0:
        return 0, f"Row {row_num}: '{col}' cannot be negative ({ival})."
    return ival, None


def validate_canonical_records(
    records: List[Dict[str, Any]],
    expected_dt_s: float = 1.0,
) -> ValidatedDataset:
    if not records:
        raise ValidationError("Dataset is empty — no readings found.", [{"code": "EMPTY"}])

    errors: List[Dict[str, Any]] = []
    parsed: List[Dict[str, Any]] = []
    seen_keys: set[Tuple[str, str]] = set()

    for idx, raw in enumerate(records, start=2):  # 1-based + header line
        ts_raw = str(raw.get("timestamp_utc", "")).strip()
        line_id = str(raw.get("line_id", "")).strip()
        batch_id = str(raw.get("batch_id", "")).strip()
        recipe = str(raw.get("recipe", "")).strip()

        if not ts_raw or not line_id or not batch_id or not recipe:
            errors.append(
                {
                    "row": idx,
                    "code": "MISSING_REQUIRED_ID",
                    "message": f"Row {idx}: timestamp_utc, line_id, batch_id, and recipe are required.",
                }
            )
            continue

        try:
            dt_obj = _parse_utc(ts_raw)
        except Exception:
            errors.append(
                {
                    "row": idx,
                    "code": "BAD_TIMESTAMP",
                    "message": f"Row {idx}: invalid ISO-8601 UTC timestamp '{ts_raw}'.",
                }
            )
            continue

        ts_norm = dt_obj.isoformat().replace("+00:00", "Z")
        dup_key = (line_id, ts_norm)
        if dup_key in seen_keys:
            errors.append(
                {
                    "row": idx,
                    "code": "DUPLICATE_TIMESTAMP",
                    "message": f"Row {idx}: duplicate timestamp '{ts_norm}' within line '{line_id}'.",
                }
            )
            continue
        seen_keys.add(dup_key)

        main_kw, err = _parse_optional_non_negative_float(raw.get("main_kw"), "main_kw", idx)
        if err:
            errors.append({"row": idx, "code": "INVALID_MAIN_KW", "message": err})
        elif main_kw is None:
            errors.append(
                {"row": idx, "code": "MISSING_MAIN_KW", "message": f"Row {idx}: 'main_kw' is required."}
            )

        gas_val, err = _parse_optional_non_negative_float(raw.get("gas_kwh_lhv"), "gas_kwh_lhv", idx)
        if err:
            errors.append({"row": idx, "code": "INVALID_GAS", "message": err})

        mix_stm, err = _parse_optional_non_negative_float(raw.get("mixer_steam_kg"), "mixer_steam_kg", idx)
        if err:
            errors.append({"row": idx, "code": "INVALID_MIXER_STEAM", "message": err})

        past_stm, err = _parse_optional_non_negative_float(
            raw.get("pasteurizer_steam_kg"), "pasteurizer_steam_kg", idx
        )
        if err:
            errors.append({"row": idx, "code": "INVALID_PASTEURIZER_STEAM", "message": err})

        good_units, err = _parse_non_negative_int(raw.get("good_units_delta"), "good_units_delta", idx)
        if err:
            errors.append({"row": idx, "code": "BAD_UNITS", "message": err})

        if main_kw is not None:
            parsed.append(
                {
                    "_dt": dt_obj,
                    "timestamp_utc": ts_norm,
                    "line_id": line_id,
                    "batch_id": batch_id,
                    "recipe": recipe,
                    "main_kw": main_kw,
                    "gas_kwh_lhv": gas_val,
                    "mixer_steam_kg": mix_stm,
                    "pasteurizer_steam_kg": past_stm,
                    "good_units_delta": good_units,
                }
            )

    if errors:
        raise ValidationError(
            f"Validation failed with {len(errors)} error(s). First error: {errors[0]['message']}",
            errors,
        )

    # Sort chronologically by timestamp
    parsed.sort(key=lambda r: r["_dt"])

    gap_details: List[Dict[str, Any]] = []
    missing_thermal_count = 0
    warnings: List[str] = []

    for i, row in enumerate(parsed):
        row["seq_idx"] = i
        if i == 0:
            row["dt_s"] = expected_dt_s
            row["is_gap_before"] = False
            row["gap_missing_s"] = 0.0
        else:
            delta = (row["_dt"] - parsed[i - 1]["_dt"]).total_seconds()
            if delta > expected_dt_s + 1e-6:
                missing_s = delta - expected_dt_s
                # CRITICAL: Do NOT extend the preceding/current power across missing time!
                row["dt_s"] = expected_dt_s
                row["is_gap_before"] = True
                row["gap_missing_s"] = missing_s
                gap_details.append(
                    {
                        "seq_idx": i,
                        "from_ts": parsed[i - 1]["timestamp_utc"],
                        "to_ts": row["timestamp_utc"],
                        "missing_seconds": round(missing_s, 3),
                    }
                )
            else:
                row["dt_s"] = max(0.0, delta)
                row["is_gap_before"] = False
                row["gap_missing_s"] = 0.0

        if (
            row["gas_kwh_lhv"] is None
            or row["mixer_steam_kg"] is None
            or row["pasteurizer_steam_kg"] is None
        ):
            missing_thermal_count += 1

    for row in parsed:
        row.pop("_dt", None)

    has_gaps = len(gap_details) > 0
    if has_gaps:
        warnings.append(
            f"Detected {len(gap_details)} timestamp gap(s); power was NOT extended across missing intervals."
        )
    if missing_thermal_count > 0:
        warnings.append(
            f"{missing_thermal_count} of {len(parsed)} interval(s) have missing thermal readings (incomplete coverage)."
        )

    if missing_thermal_count == len(parsed):
        coverage_status = "incomplete_no_thermal"
    elif missing_thermal_count > 0 or has_gaps:
        coverage_status = "incomplete"
    else:
        coverage_status = "full"

    return ValidatedDataset(
        rows=parsed,
        line_id=parsed[0]["line_id"],
        batch_id=parsed[0]["batch_id"],
        recipe=parsed[0]["recipe"],
        has_gaps=has_gaps,
        gap_count=len(gap_details),
        gap_details=gap_details,
        missing_thermal_count=missing_thermal_count,
        coverage_status=coverage_status,
        warnings=warnings,
    )


def parse_canonical_csv(csv_text: str, expected_dt_s: float = 1.0) -> ValidatedDataset:
    stripped = csv_text.strip()
    if not stripped:
        raise ValidationError("CSV file is empty.", [{"code": "EMPTY", "message": "CSV file is empty."}])

    reader = csv.DictReader(io.StringIO(stripped))
    if not reader.fieldnames:
        raise ValidationError(
            "CSV header row is missing.", [{"code": "NO_HEADER", "message": "CSV header row is missing."}]
        )

    header_set = {h.strip() for h in reader.fieldnames if h}
    missing_cols = [c for c in REQUIRED_COLUMNS if c not in header_set]
    if missing_cols:
        raise ValidationError(
            f"Missing required canonical CSV columns: {', '.join(missing_cols)}",
            [{"code": "MISSING_COLUMNS", "columns": missing_cols}],
        )

    records: List[Dict[str, Any]] = []
    for row in reader:
        # Normalize keys (trim whitespace)
        records.append({k.strip(): v for k, v in row.items() if k is not None})

    return validate_canonical_records(records, expected_dt_s=expected_dt_s)

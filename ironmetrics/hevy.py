"""Parse a workout CSV exported from Hevy into a normalized set history.

This module never uploads or stores the original CSV. It supports common
kilogram and pound export headers; unknown or invalid rows fail explicitly.
"""

from __future__ import annotations

import csv
import hashlib
import io
import math
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime

from dateutil import parser as date_parser


class HevyImportError(ValueError):
    """Raised when the source CSV cannot be safely interpreted."""


@dataclass(frozen=True)
class SetRecord:
    id: str
    workout_at: str
    workout_title: str
    exercise: str
    set_index: int
    set_type: str
    weight_kg: float | None
    reps: int | None
    rpe: float | None
    distance_km: float | None
    duration_seconds: float | None
    source: str = "hevy"

    def as_dict(self) -> dict:
        return asdict(self)


ALIASES = {
    "workout_name": "title", "workout_title": "title",
    "exercise_name": "exercise_title", "exercise": "exercise_title",
    "date": "start_time", "set_order": "set_index",
    "weight_lb": "weight_lbs", "weight_pounds": "weight_lbs",
    "distance_mi": "distance_miles", "seconds": "duration_seconds",
}


def _number(raw: str | None, field: str) -> float | None:
    if raw is None or not str(raw).strip():
        return None
    try:
        value = float(str(raw).strip().replace(",", "."))
    except ValueError as exc:
        raise HevyImportError(f"Invalid {field}: {raw!r}") from exc
    if not math.isfinite(value) or value < 0:
        raise HevyImportError(f"Invalid {field}: must be finite and nonnegative")
    return value


def _integer(raw: str | None, field: str) -> int | None:
    val = _number(raw, field)
    if val is None:
        return None
    if not val.is_integer():
        raise HevyImportError(f"Invalid {field}: must be an integer")
    return int(val)


def _datetime(raw: str | None) -> str:
    if not raw or not raw.strip():
        raise HevyImportError("Missing start_time")
    try:
        parsed: datetime = date_parser.parse(raw.strip())
    except (ValueError, OverflowError, TypeError) as exc:
        raise HevyImportError(f"Unsupported start_time: {raw!r}") from exc
    return parsed.isoformat(timespec="seconds")


def _canonical_header(header: str) -> str:
    key = header.strip().lstrip("\ufeff").casefold().replace(" ", "_").replace("-", "_")
    return ALIASES.get(key, key)


def _decode(csv_bytes: bytes) -> str:
    if not csv_bytes:
        raise HevyImportError("The CSV file is empty")
    if len(csv_bytes) > 10 * 1024 * 1024:
        raise HevyImportError("Maximum supported file size is 10 MB")
    encodings = ["utf-16"] if csv_bytes.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "cp1250"]
    for encoding in encodings:
        try:
            return csv_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise HevyImportError("Cannot decode this CSV (expected UTF-8 or UTF-16)")


def parse_hevy_csv(csv_bytes: bytes) -> list[SetRecord]:
    """Parse every row or fail atomically; caller should preview before saving.

    Set IDs depend on workout start, workout name, exercise, set index and
    occurrence order. Reimporting the same export updates rather than duplicates.
    """
    text = _decode(csv_bytes)
    first = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(first, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        raise HevyImportError("Missing header row")
    headers = [_canonical_header(h) for h in reader.fieldnames]
    if len(headers) != len(set(headers)):
        raise HevyImportError("Duplicate CSV column names after normalization")
    required = {"title", "start_time", "exercise_title"}
    if missing := required.difference(headers):
        raise HevyImportError("Missing required Hevy columns: " + ", ".join(sorted(missing)))
    if not {"weight_kg", "weight_lbs", "reps", "distance_km", "distance_miles", "duration_seconds"}.intersection(headers):
        raise HevyImportError("No supported set measurement columns found")

    output: list[SetRecord] = []
    used: dict[str, int] = defaultdict(int)
    inferred_indices: dict[tuple[str, str, str], int] = defaultdict(int)
    for row_number, values in enumerate(reader, start=2):
        if row_number > 100_001:
            raise HevyImportError("Maximum supported CSV size is 100000 rows")
        try:
            if None in values:
                raise HevyImportError("Incorrect number of columns")
            row = {name: (values.get(original) or "").strip()
                   for name, original in zip(headers, reader.fieldnames, strict=True)}
            if not any(row.values()):
                continue
            title = row["title"].strip()
            exercise = row["exercise_title"].strip()
            if not title or not exercise:
                raise HevyImportError("Workout and exercise names must not be empty")
            stamp = _datetime(row["start_time"])
            set_idx = _integer(row.get("set_index"), "set_index")
            if set_idx is None:
                # Stable relative to CSV export ordering when Hevy omits set_index.
                group = (stamp, title, exercise)
                set_idx = inferred_indices[group]
                inferred_indices[group] += 1
            set_type = (row.get("set_type") or "normal").lower()
            weight_kg = _number(row.get("weight_kg"), "weight_kg")
            weight_lbs = _number(row.get("weight_lbs"), "weight_lbs")
            if weight_kg is not None and weight_lbs is not None:
                raise HevyImportError("Both weight_kg and weight_lbs are populated; check your export")
            if weight_lbs is not None:
                weight_kg = round(weight_lbs * 0.45359237, 4)
            reps = _integer(row.get("reps"), "reps")
            rpe = _number(row.get("rpe"), "rpe")
            if rpe is not None and not 0 <= rpe <= 10:
                raise HevyImportError("RPE must be between 0 and 10")
            distance_km = _number(row.get("distance_km"), "distance_km")
            distance_miles = _number(row.get("distance_miles"), "distance_miles")
            if distance_km is not None and distance_miles is not None:
                raise HevyImportError("Both distance columns are populated")
            if distance_miles is not None:
                distance_km = round(distance_miles * 1.609344, 4)
            duration = _number(row.get("duration_seconds"), "duration_seconds")
            if all(v is None for v in (weight_kg, reps, distance_km, duration)):
                raise HevyImportError("Set has no supported weight, reps, distance or duration")
            base = f"{stamp}\x1f{title}\x1f{exercise}\x1f{set_idx}"
            occurrence = used[base]
            used[base] += 1
            uid = "hevy:" + hashlib.sha256(f"{base}\x1f{occurrence}".encode()).hexdigest()[:32]
            output.append(SetRecord(uid, stamp, title, exercise, set_idx, set_type,
                                    weight_kg, reps, rpe, distance_km, duration))
        except HevyImportError as exc:
            raise HevyImportError(f"CSV row {row_number}: {exc}") from exc
    if not output:
        raise HevyImportError("The CSV contains no workout sets")
    return output

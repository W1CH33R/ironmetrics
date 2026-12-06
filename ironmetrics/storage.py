"""SQLite persistence. Workout data never leave the user's computer."""

from __future__ import annotations

import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import pandas as pd

from .hevy import SetRecord

COLUMNS = ("id", "workout_at", "workout_title", "exercise", "set_index",
           "set_type", "weight_kg", "reps", "rpe", "distance_km", "duration_seconds", "source")
VALUE_COLUMNS = COLUMNS[1:]


def database_path() -> Path:
    return Path(os.environ.get("IRONMETRICS_DB_PATH", "local_data/ironmetrics.db"))


@contextmanager
def connection(path: str | Path | None = None):
    db_path = Path(path) if path is not None else database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("""CREATE TABLE IF NOT EXISTS workout_sets (
            id TEXT PRIMARY KEY,
            workout_at TEXT NOT NULL,
            workout_title TEXT NOT NULL,
            exercise TEXT NOT NULL,
            set_index INTEGER NOT NULL CHECK (set_index >= 0),
            set_type TEXT NOT NULL,
            weight_kg REAL CHECK (weight_kg >= 0),
            reps INTEGER CHECK (reps >= 0),
            rpe REAL CHECK (rpe BETWEEN 0 AND 10),
            distance_km REAL CHECK (distance_km >= 0),
            duration_seconds REAL CHECK (duration_seconds >= 0),
            source TEXT NOT NULL CHECK (source IN ('hevy','manual')),
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sets_date_exercise ON workout_sets(workout_at, exercise)")
        conn.commit()
        yield conn
    finally:
        conn.close()


def import_sets(records: list[SetRecord], path: str | Path | None = None) -> dict[str, int]:
    """Atomic, idempotent import. Changed values replace previous exports."""
    counts = {"added": 0, "updated": 0, "unchanged": 0}
    with connection(path) as conn, conn:
        for record in records:
            obj = record.as_dict()
            existing = conn.execute("SELECT * FROM workout_sets WHERE id = ?", (record.id,)).fetchone()
            if existing is not None:
                if all(existing[col] == obj[col] for col in VALUE_COLUMNS):
                    counts["unchanged"] += 1
                    continue
                cols = ", ".join(f"{col} = ?" for col in VALUE_COLUMNS)
                conn.execute(f"UPDATE workout_sets SET {cols}, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                             tuple(obj[c] for c in VALUE_COLUMNS) + (record.id,))
                counts["updated"] += 1
            else:
                conn.execute(f"INSERT INTO workout_sets ({', '.join(COLUMNS)}) VALUES ({', '.join('?' for _ in COLUMNS)})",
                             tuple(obj[c] for c in COLUMNS))
                counts["added"] += 1
    return counts


def has_workouts() -> bool:
    """Choose the initial mode without loading private workout rows."""
    if not database_path().is_file():
        return False
    with connection() as conn:
        return conn.execute("SELECT 1 FROM workout_sets LIMIT 1").fetchone() is not None


def all_sets(path: str | Path | None = None) -> pd.DataFrame:
    with connection(path) as conn:
        return pd.read_sql_query("SELECT " + ", ".join(COLUMNS) + " FROM workout_sets ORDER BY workout_at, exercise, set_index", conn)


def add_manual(workout_at: datetime, workout_title: str, exercise: str, weight_kg: float,
               reps: int, sets: int, rpe: float | None = None,
               path: str | Path | None = None) -> int:
    title, exercise = workout_title.strip(), exercise.strip()
    if not title or not exercise:
        raise ValueError("Workout and exercise names are required")
    if not (0 <= weight_kg <= 5000 and 1 <= reps <= 1000 and 1 <= sets <= 30):
        raise ValueError("Check weight, repetitions and number of sets")
    if rpe is not None and not 0 <= rpe <= 10:
        raise ValueError("RPE must be between 0 and 10")
    timestamp = workout_at.isoformat(timespec="seconds")
    with connection(path) as conn, conn:
        # Reserve the next positions while holding the SQLite writer lock.
        conn.execute("BEGIN IMMEDIATE")
        first = conn.execute("""
            SELECT COALESCE(MAX(set_index), -1) + 1 FROM workout_sets
            WHERE workout_at=? AND workout_title=? AND exercise=?
        """, (timestamp, title, exercise)).fetchone()[0]
        for index in range(first, first + sets):
            conn.execute("""INSERT INTO workout_sets
                (id, workout_at, workout_title, exercise, set_index, set_type,
                 weight_kg, reps, rpe, source)
                VALUES (?,?,?,?,?,'normal',?,?,?,'manual')""",
                ("manual:" + uuid.uuid4().hex, timestamp, title, exercise, index,
                 weight_kg, reps, rpe))
    return sets


def update_manual(record_id: str, *, workout_title: str, exercise: str,
                  weight_kg: float, reps: int, rpe: float | None,
                  path: str | Path | None = None) -> bool:
    if not workout_title.strip() or not exercise.strip():
        raise ValueError("Names are required")
    if weight_kg < 0 or reps < 1 or rpe is not None and not 0 <= rpe <= 10:
        raise ValueError("Invalid set values")
    with connection(path) as conn, conn:
        cur = conn.execute("""UPDATE workout_sets SET workout_title=?, exercise=?,
            weight_kg=?, reps=?, rpe=?, updated_at=CURRENT_TIMESTAMP
            WHERE id=? AND source='manual'""",
            (workout_title.strip(), exercise.strip(), weight_kg, reps, rpe, record_id))
    return cur.rowcount == 1


def delete_manual(record_id: str, path: str | Path | None = None) -> bool:
    with connection(path) as conn, conn:
        cur = conn.execute("DELETE FROM workout_sets WHERE id=? AND source='manual'", (record_id,))
    return cur.rowcount == 1

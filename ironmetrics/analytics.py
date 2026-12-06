"""Transparent, deterministic strength metrics; no claims of ML prediction."""

from __future__ import annotations

import pandas as pd

WORKING_TYPES = {"normal", "failure", "dropset", "drop set"}


def epley_1rm(weight_kg: float | None, reps: int | None) -> float | None:
    """Estimate 1RM for 1–10 reps; not a measured maximum."""
    if weight_kg is None or reps is None or weight_kg <= 0 or not 1 <= reps <= 10:
        return None
    return float(weight_kg) if reps == 1 else float(weight_kg) * (1 + int(reps) / 30)


def with_metrics(data: pd.DataFrame) -> pd.DataFrame:
    result = data.copy()
    if result.empty:
        for col in ("day", "week", "volume_kg", "estimated_1rm", "working"):
            result[col] = pd.Series(dtype="object")
        return result
    result["timestamp"] = pd.to_datetime(result["workout_at"], utc=True, errors="coerce")
    if result["timestamp"].isna().any():
        raise ValueError("Invalid workout timestamp in stored data")
    # Displayed day uses the wall-clock date as entered/exported, not converted UTC.
    result["day"] = pd.to_datetime(result["workout_at"].str[:10]).dt.date
    result["week"] = pd.to_datetime(result["day"]).dt.to_period("W-SUN").apply(lambda p: p.start_time.date())
    result["working"] = result["set_type"].str.casefold().isin(WORKING_TYPES)
    weights = pd.to_numeric(result["weight_kg"], errors="coerce")
    reps = pd.to_numeric(result["reps"], errors="coerce")
    result["volume_kg"] = (weights * reps).where(result["working"], 0).fillna(0.0)
    valid = result["working"] & weights.gt(0) & reps.between(1, 10)
    result["estimated_1rm"] = (weights * (1 + reps / 30)).where(valid)
    result.loc[valid & reps.eq(1), "estimated_1rm"] = weights
    return result


def overview(data: pd.DataFrame) -> dict:
    enriched = with_metrics(data)
    work = enriched[enriched["working"]] if not enriched.empty else enriched
    sessions = 0 if enriched.empty else enriched[["workout_at", "workout_title"]].drop_duplicates().shape[0]
    return {
        "sessions": int(sessions),
        "working_sets": int(len(work)),
        "volume_kg": float(work["volume_kg"].sum()) if len(work) else 0.0,
        "estimated_1rm": None if work.empty or work["estimated_1rm"].isna().all()
        else float(work["estimated_1rm"].max()),
    }

"""Synthetic demo workouts; never written to the user's database."""

from datetime import datetime, timedelta
import pandas as pd


def demo_sets() -> pd.DataFrame:
    base = datetime(2026, 8, 3, 18, 0)
    # Weekly top sets in kilograms. Each lift has its own pauses and lighter weeks.
    exercises = [
        ("Upper A", "Bench Press (Barbell)", 7, [72.5, 75, 75, 77.5, 75, 77.5, 80, 80, 77.5, 80, 82.5, 82.5]),
        ("Upper A", "Bent Over Row (Barbell)", 9, [67.5, 67.5, 70, 70, 72.5, 65, 70, 72.5, 75, 75, 75, 77.5]),
        ("Lower", "Squat (Barbell)", 6, [87.5, 90, 92.5, 92.5, 95, 85, 92.5, 97.5, 100, 97.5, 102.5, 105]),
        ("Lower", "Romanian Deadlift (Barbell)", 8, [82.5, 82.5, 85, 87.5, 90, 90, 87.5, 90, 92.5, 95, 95, 92.5]),
        ("Upper B", "Overhead Press (Barbell)", 7, [45, 45, 45, 47.5, 47.5, 42.5, 45, 47.5, 47.5, 47.5, 50, 50]),
        ("Upper B", "Lat Pulldown", 10, [55, 60, 60, 60, 55, 60, 65, 65, 65, 60, 65, 70]),
    ]
    result = []
    for week in range(12):
        for session, weekday in enumerate((0, 2, 4)):
            workout = ("Upper A", "Lower", "Upper B")[session]
            start = base + timedelta(weeks=week, days=weekday)
            for title, exercise, reps, top_sets in exercises:
                if title != workout:
                    continue
                for set_index in range(3):
                    result.append({
                        "id": f"demo:{week}:{session}:{exercise}:{set_index}",
                        "workout_at": start.isoformat(timespec="seconds"),
                        "workout_title": workout,
                        "exercise": exercise,
                        "set_index": set_index,
                        "set_type": "normal",
                        "weight_kg": top_sets[week] - (2.5 if set_index else 0),
                        "reps": reps - (set_index == 2),
                        "rpe": 7.5 + set_index * 0.5,
                        "distance_km": None,
                        "duration_seconds": None,
                        "source": "demo",
                    })
    return pd.DataFrame(result)

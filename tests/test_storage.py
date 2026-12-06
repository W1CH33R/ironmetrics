from datetime import datetime
from pathlib import Path

from ironmetrics.hevy import parse_hevy_csv
from ironmetrics.storage import add_manual, all_sets, delete_manual, import_sets, update_manual

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "hevy_demo.csv"


def test_idempotent_csv_import_and_updates(tmp_path):
    path = tmp_path / "ironmetrics.db"
    raw = SAMPLE.read_bytes()
    parsed = parse_hevy_csv(raw)
    assert import_sets(parsed, path) == {"added": 4, "updated": 0, "unchanged": 0}
    assert import_sets(parsed, path) == {"added": 0, "updated": 0, "unchanged": 4}
    updated = parse_hevy_csv(raw.replace(b"70,8,8", b"72.5,8,8"))
    assert import_sets(updated, path) == {"added": 0, "updated": 1, "unchanged": 3}
    assert all_sets(path).shape[0] == 4
    assert all_sets(path).loc[all_sets(path).reps.eq(8), "weight_kg"].iloc[0] == 72.5


def test_manual_create_edit_delete(tmp_path):
    path = tmp_path / "ironmetrics.db"
    assert add_manual(datetime(2026, 9, 1, 18), "Upper", "Bench", 70, 6, 3, 8, path) == 3
    records = all_sets(path)
    assert records.shape[0] == 3
    uid = records.id.iloc[0]
    assert update_manual(uid, workout_title="Upper", exercise="Bench", weight_kg=75, reps=5,
                         rpe=9, path=path)
    assert all_sets(path).loc[all_sets(path).id.eq(uid), "weight_kg"].iloc[0] == 75
    assert delete_manual(uid, path)
    assert not delete_manual(uid, path)
    assert len(all_sets(path)) == 2


def test_hevy_sets_cannot_be_deleted_or_changed_as_manual(tmp_path):
    path = tmp_path / "ironmetrics.db"
    import_sets(parse_hevy_csv(SAMPLE.read_bytes()), path)
    hevy_id = all_sets(path).id.iloc[0]
    assert not delete_manual(hevy_id, path)
    assert not update_manual(hevy_id, workout_title="Other", exercise="Other", weight_kg=100,
                             reps=10, rpe=None, path=path)
    assert len(all_sets(path)) == 4


def test_manual_input_validation(tmp_path):
    import pytest
    with pytest.raises(ValueError):
        add_manual(datetime(2026, 1, 1), "", "Bench", 40, 8, 1, path=tmp_path / "db.sqlite")
    with pytest.raises(ValueError):
        add_manual(datetime(2026, 1, 1), "Upper", "Bench", -40, 8, 1, path=tmp_path / "db.sqlite")


def test_append_sets_to_same_exercise(tmp_path):
    path = tmp_path / "workouts.db"
    start = datetime(2026, 9, 1, 18)
    add_manual(start, "Upper", "Bench", 70, 6, 2, path=path)
    add_manual(start, "Upper", "Bench", 75, 5, 1, path=path)
    add_manual(start, "Upper", "Row", 60, 8, 1, path=path)
    assert all_sets(path)["set_index"].tolist() == [0, 1, 2, 0]

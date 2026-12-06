"""UI regression tests using disposable SQLite files and synthetic workouts."""

from datetime import datetime
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from ironmetrics import storage
from ironmetrics.demo import demo_sets

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = (ROOT / "samples" / "hevy_demo.csv").read_bytes()


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("IRONMETRICS_DB_PATH", str(tmp_path / "journal.db"))
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()


def visit(app, name):
    app.radio(key="navigation").set_value(name).run()
    assert not app.exception


def test_manual_journal_round_trip(app):
    assert app.toggle[0].value
    app.toggle[0].set_value(False).run()
    visit(app, "Log Workout")
    app.text_input[0].set_value("Test session")
    app.text_input[1].set_value("Test lift")
    app.number_input[0].set_value(72.5)
    app.number_input[1].set_value(6)
    app.button[0].click().run()
    assert not app.exception
    saved = storage.all_sets()
    assert len(saved) == 1
    assert (saved.iloc[0].weight_kg, saved.iloc[0].reps) == (72.5, 6)
    fresh = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
    assert not fresh.toggle[0].value
    visit(fresh, "Strength")
    assert fresh.selectbox[0].options == ["Test lift"]
    visit(fresh, "History")
    fresh.number_input[0].set_value(75.0)
    fresh.button[0].click().run()
    assert not fresh.exception
    assert storage.all_sets().iloc[0].weight_kg == 75.0
    assert fresh.button[-1].disabled
    fresh.checkbox[0].check().run()
    fresh.button[-1].click().run()
    assert not fresh.exception
    assert storage.all_sets().empty


def test_demo_is_read_only_and_skips_private_rows(app, monkeypatch):
    assert not storage.database_path().exists()
    storage.add_manual(datetime(2026, 1, 1), "Private", "Private lift", 70, 8, 1)
    before = storage.all_sets()
    with monkeypatch.context() as guard:
        guard.setattr(storage, "all_sets", lambda: pytest.fail("Demo read private sets"))
        for page in ["Overview", "Strength", "History", "Log Workout", "Import Hevy"]:
            visit(app, page)
            assert not app.get("file_uploader")
            assert not app.get("download_button")
            assert not app.text_input
            if page == "Strength":
                assert "Private lift" not in app.selectbox[0].options
    assert storage.all_sets().equals(before)
    app.toggle[0].set_value(False).run()
    visit(app, "Strength")
    assert app.selectbox[0].options == ["Private lift"]


def test_import_preview_reimport_and_invalid_file(app):
    app.toggle[0].set_value(False).run()
    visit(app, "Import Hevy")
    app.get("file_uploader")[0].upload("demo.csv", SAMPLE, "text/csv").run()
    assert not app.exception
    assert len(app.dataframe[0].value) == 4
    assert storage.all_sets().empty
    app.button[0].click().run()
    before = storage.all_sets()
    assert len(before) == 4
    app.button[0].click().run()
    assert "4 unchanged" in app.success[-1].value
    assert storage.all_sets().equals(before)
    app.get("file_uploader")[0].clear().run()
    invalid = SAMPLE.replace(b"70,8,8", b"90,8,8").replace(b"70,7,9", b"bad,7,9")
    app.get("file_uploader")[0].upload("invalid.csv", invalid, "text/csv").run()
    assert "row 3" in app.error[0].value
    assert not app.button
    assert storage.all_sets().equals(before)


def test_demo_has_distinct_reproducible_progressions():
    demo = demo_sets()
    assert demo.equals(demo_sets())
    profiles = set()
    for _, sets in demo.groupby("exercise"):
        top = sets.groupby("workout_at").weight_kg.max()
        profiles.add(tuple(top.diff().dropna()))
    assert len(profiles) == demo.exercise.nunique() == 6

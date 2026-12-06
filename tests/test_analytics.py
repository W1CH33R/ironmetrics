import pytest

from ironmetrics.analytics import epley_1rm, overview, with_metrics
from ironmetrics.demo import demo_sets
from ironmetrics.storage import all_sets


def test_epley_known_cases():
    assert epley_1rm(100, 1) == 100
    assert epley_1rm(90, 10) == 120
    assert epley_1rm(80, 12) is None
    assert epley_1rm(None, 5) is None


def test_demo_not_written_to_database(tmp_path):
    path = tmp_path / "private.db"
    demo = demo_sets()
    assert len(demo) == 216
    assert all_sets(path).empty
    result = overview(demo)
    assert result["sessions"] == 36
    assert result["working_sets"] == 216
    assert result["volume_kg"] > 0
    assert result["estimated_1rm"] is not None
    assert all_sets(path).empty


def test_metrics_exclude_warmups():
    df = demo_sets().head(3)
    df.loc[df.index[0], "set_type"] = "warmup"
    enriched = with_metrics(df)
    assert enriched.working.sum() == 2
    assert enriched.loc[enriched.set_type.eq("warmup"), "volume_kg"].iloc[0] == 0
    assert enriched.loc[enriched.set_type.eq("warmup"), "estimated_1rm"].isna().all()


def test_empty_overview(tmp_path):
    result = overview(all_sets(tmp_path / "empty.db"))
    assert result == {"sessions": 0, "working_sets": 0, "volume_kg": 0.0, "estimated_1rm": None}

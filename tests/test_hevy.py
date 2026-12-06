from pathlib import Path

import pytest

from ironmetrics.hevy import HevyImportError, parse_hevy_csv

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "hevy_demo.csv"


def test_realistic_sample_export():
    result = parse_hevy_csv(SAMPLE.read_bytes())
    assert len(result) == 4
    assert result[0].exercise == "Bench Press (Barbell)"
    assert result[0].weight_kg == 70.0
    assert result[0].reps == 8
    assert result[0].set_type == "normal"


def test_pound_conversion():
    csv = b"title,start_time,exercise_title,set_index,weight_lbs,reps\nA,2026-08-01 18:00:00,Bench,0,220,5\n"
    result = parse_hevy_csv(csv)
    assert result[0].weight_kg == pytest.approx(99.7903, abs=1e-4)


def test_invalid_row_rejects_whole_file():
    raw = SAMPLE.read_text().replace("70,7,9", "oops,7,9").encode()
    with pytest.raises(HevyImportError, match="row 3"):
        parse_hevy_csv(raw)


def test_empty_data_rejected():
    with pytest.raises(HevyImportError, match="no workout sets"):
        parse_hevy_csv(b"title,start_time,exercise_title,reps\n")


def test_duplicate_columns_rejected():
    with pytest.raises(HevyImportError, match="Duplicate"):
        parse_hevy_csv(b"title,workout_name,start_time,exercise_title,reps\nA,A,2026-01-01,B,1\n")


def test_invalid_rpe_and_reps():
    with pytest.raises(HevyImportError, match="RPE"):
        parse_hevy_csv(b"title,start_time,exercise_title,reps,rpe\nA,2026-01-01,B,5,11\n")
    with pytest.raises(HevyImportError, match="integer"):
        parse_hevy_csv(b"title,start_time,exercise_title,reps\nA,2026-01-01,B,3.5\n")


def test_semicolon_delimited_utf8_bom():
    result = parse_hevy_csv("title;start_time;exercise_title;weight_kg;reps\nUpper;2026-08-01;Bench;50;5\n".encode("utf-8-sig"))
    assert len(result) == 1
    assert result[0].weight_kg == 50


def test_changed_set_values_preserve_id():
    first = parse_hevy_csv(SAMPLE.read_bytes())
    revised = parse_hevy_csv(SAMPLE.read_text().replace("70,8,8", "72.5,8,8").encode())
    assert first[0].id == revised[0].id
    assert revised[0].weight_kg == 72.5


def test_csv_with_only_cardio_values():
    result = parse_hevy_csv(b"title,start_time,exercise_title,distance_km,duration_seconds\nCardio,2026-01-01 10:00:00,Run,5,1500\n")
    assert result[0].distance_km == 5.0
    assert result[0].reps is None

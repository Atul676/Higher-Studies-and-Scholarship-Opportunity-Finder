"""Unit tests for seed.py CSV ingestion and schema initialization."""

from pathlib import Path
import csv
import io
import sqlite3

import pytest

import database
import seed

REPO_ROOT = Path(__file__).resolve().parent.parent


def _prepare_seed_workdir(tmp_path, csv_text, monkeypatch):
    """Set up temporary working directory with schema.sql and data/opportunities.csv."""
    (tmp_path / "schema.sql").write_text(
        (REPO_ROOT / "schema.sql").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "opportunities.csv").write_text(csv_text, encoding="utf-8")

    db_file = tmp_path / "seeded.db"
    monkeypatch.setattr(database, "DB_FILE", str(db_file))
    monkeypatch.chdir(tmp_path)
    return db_file


def test_seed_main_loads_real_repository_csv(tmp_path, monkeypatch, capsys):
    real_csv = (REPO_ROOT / "data" / "opportunities.csv").read_text(encoding="utf-8")
    expected = len(list(csv.DictReader(io.StringIO(real_csv))))
    _prepare_seed_workdir(tmp_path, real_csv, monkeypatch)

    seed.main()
    captured = capsys.readouterr().out
    assert f"Done. Loaded {expected} opportunities." in captured

    conn = database.get_db()
    rows = conn.execute("SELECT * FROM opportunities").fetchall()
    conn.close()
    assert len(rows) == expected
    chevening = next(r for r in rows if r["title"] == "Chevening Scholarship")
    assert chevening["funding_amount"] is None
    assert chevening["min_gpa_percent"] == 60.0
    assert chevening["min_english"] == 6.5
    assert all(r["funding_amount"] is None or isinstance(r["funding_amount"], float) for r in rows)


def test_seed_main_converts_blank_fields_to_none_and_numbers_to_float(tmp_path, monkeypatch):
    csv_text = (
        "type,title,institution,country,degree_level,subject,description,"
        "funding_type,funding_amount,min_gpa_percent,min_english,eligible_countries,deadline,official_url\n"
        "programme,  MSc AI  ,  Uni Test ,Germany,Masters,AI, ,None, , , , , ,https://example.edu\n"
    )
    _prepare_seed_workdir(tmp_path, csv_text, monkeypatch)

    seed.main()
    conn = database.get_db()
    row = conn.execute("SELECT * FROM opportunities").fetchone()
    conn.close()

    assert row["title"] == "MSc AI"
    assert row["institution"] == "Uni Test"
    assert row["description"] is None
    assert row["funding_amount"] is None
    assert row["min_gpa_percent"] is None
    assert row["min_english"] is None
    assert row["deadline"] is None


def test_seed_main_raises_on_non_numeric_number_column(tmp_path, monkeypatch):
    csv_text = (
        "type,title,institution,country,degree_level,subject,description,"
        "funding_type,funding_amount,min_gpa_percent,min_english,eligible_countries,deadline,official_url\n"
        "scholarship,Bad Row,Uni,Germany,Masters,CS,Desc,Full,not-a-number,70,6.5,,2027-01-01,https://example.edu\n"
    )
    _prepare_seed_workdir(tmp_path, csv_text, monkeypatch)

    with pytest.raises(ValueError):
        seed.main()


def test_seed_main_raises_on_invalid_check_constraint_type(tmp_path, monkeypatch):
    csv_text = (
        "type,title,institution,country,degree_level,subject,description,"
        "funding_type,funding_amount,min_gpa_percent,min_english,eligible_countries,deadline,official_url\n"
        "internship,Bad Type,Uni,Germany,Masters,CS,Desc,Full,,70,6.5,,2027-01-01,https://example.edu\n"
    )
    _prepare_seed_workdir(tmp_path, csv_text, monkeypatch)

    with pytest.raises(sqlite3.IntegrityError):
        seed.main()


def test_seed_main_raises_on_missing_csv_column(tmp_path, monkeypatch):
    csv_text = "type,title,institution\nscholarship,Incomplete,Uni\n"
    _prepare_seed_workdir(tmp_path, csv_text, monkeypatch)

    with pytest.raises(KeyError):
        seed.main()

"""Unit tests for helper functions in app.py, auth.py, database.py, and applications.py."""

from datetime import date, timedelta
import sqlite3

import pytest

import app as app_module
import applications
import auth
import database


class TestFlagUrl:
    @pytest.mark.parametrize(
        ("country", "width", "expected"),
        [
            ("Germany", 80, "https://flagcdn.com/w80/de.png"),
            ("United Kingdom", 320, "https://flagcdn.com/w320/gb.png"),
            ("Europe", 40, "https://flagcdn.com/w40/eu.png"),
            ("Bosnia and Herz.", 20, "https://flagcdn.com/w20/ba.png"),
            ("Unknownland", 80, None),
            ("", 80, None),
            (None, 80, None),
        ],
    )
    def test_flag_url_mappings(self, country, width, expected):
        assert app_module.flag_url(country, width=width) == expected


class TestSlugify:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("University of Edinburgh", "university-of-edinburgh"),
            ("ETH Zurich!", "eth-zurich"),
            ("  MIT / CSAIL (2026)  ", "mit-csail-2026"),
            ("already-slugged", "already-slugged"),
            ("___", ""),
        ],
    )
    def test_slugify_normalizes_text(self, raw, expected):
        assert app_module.slugify(raw) == expected


class TestCoverFor:
    def test_cover_for_uses_json_sources_flags_and_deterministic_hue(self, monkeypatch):
        monkeypatch.setattr(
            app_module,
            "IMAGE_SOURCES",
            {"ETH Zurich": {"image": "https://ethz.ch/hero.jpg", "wiki": "ETH Zurich"}},
        )
        cover = app_module.cover_for(
            "ETH Zurich", url="https://ethz.ch/en.html", country="Switzerland"
        )
        assert cover["official"] == "https://ethz.ch/hero.jpg"
        assert cover["wiki"] == "ETH Zurich"
        assert cover["site"] == "https://ethz.ch/en.html"
        assert cover["flag"] == "https://flagcdn.com/w320/ch.png"
        assert cover["flag_small"] == "https://flagcdn.com/w80/ch.png"
        assert cover["initials"] == "EZ"
        assert 0 <= cover["hue"] < 360
        assert cover["hue"] == app_module.cover_for("ETH Zurich")["hue"]

    def test_cover_for_initials_fallback_for_lowercase_institution(self):
        cover = app_module.cover_for("example lab", country="Nowhere")
        assert cover["initials"] == "EX"
        assert cover["flag"] is None
        assert cover["flag_small"] is None
        assert cover["image"] is None

    def test_cover_for_detects_local_university_image(self, tmp_path, monkeypatch):
        img_dir = tmp_path / "static" / "img" / "universities"
        img_dir.mkdir(parents=True)
        (img_dir / "oxford-college.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        monkeypatch.setattr(app_module.app, "root_path", str(tmp_path))

        cover = app_module.cover_for("Oxford College", country="United Kingdom")
        assert cover["image"] == "/static/img/universities/oxford-college.png"


class TestDaysLeft:
    @pytest.mark.parametrize(
        ("offset", "expected"),
        [
            (0, 0),
            (1, 1),
            (30, 30),
            (-5, -5),
        ],
    )
    def test_days_left_offsets(self, offset, expected):
        target = (date.today() + timedelta(days=offset)).isoformat()
        assert app_module.days_left(target) == expected

    @pytest.mark.parametrize("empty_value", [None, ""])
    def test_days_left_empty_returns_none(self, empty_value):
        assert app_module.days_left(empty_value) is None

    @pytest.mark.parametrize("bad_date", ["not-a-date", "2027/01/01", "2027-13-45"])
    def test_days_left_invalid_iso_raises_value_error(self, bad_date):
        with pytest.raises(ValueError):
            app_module.days_left(bad_date)


class TestDescribe:
    @pytest.mark.parametrize(
        ("raw", "expected_text", "expected_sample"),
        [
            ("Funded programme. SAMPLE DATA - verify on site.", "Funded programme.", True),
            ("Lab role. PLACEHOLDER - replace soon.", "Lab role.", True),
            ("Real scholarship description.", "Real scholarship description.", False),
            ("", "", False),
            (None, "", False),
        ],
    )
    def test_describe_strips_markers(self, raw, expected_text, expected_sample):
        text, is_sample = app_module.describe(raw)
        assert text == expected_text
        assert is_sample is expected_sample


class TestSafeNext:
    def test_safe_next_allows_internal_relative_paths(self, app):
        with app.test_request_context():
            assert auth.safe_next("/profile") == "/profile"
            assert auth.safe_next("/search?q=mit") == "/search?q=mit"

    @pytest.mark.parametrize(
        "unsafe_target",
        [
            "",
            None,
            "https://evil.example.com",
            "http://localhost/phish",
            "//evil.example.com/steal",
            "javascript:alert(1)",
            "profile",
        ],
    )
    def test_safe_next_rejects_external_or_invalid_targets(self, app, unsafe_target):
        with app.test_request_context():
            assert auth.safe_next(unsafe_target) == "/"


class TestDatabaseAndCounted:
    def test_get_db_enables_row_factory_and_foreign_keys(self, seeded_db):
        conn = database.get_db()
        try:
            fk_status = conn.execute("PRAGMA foreign_keys").fetchone()[0]
            assert fk_status == 1
            row = conn.execute("SELECT title FROM opportunities LIMIT 1").fetchone()
            assert row["title"] is not None
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO applications (user_id, opportunity_id) VALUES (?, ?)",
                    (99999, 1),
                )
        finally:
            conn.close()

    def test_country_counts_matches_seeded_rows(self, seeded_db):
        counts = database.country_counts()
        assert counts == {
            "United States": 1,
            "Germany": 2,
            "Switzerland": 1,
            "United Kingdom": 2,
            "Canada": 1,
            "Netherlands": 1,
        }

    def test_counted_groups_and_supports_where_clause(self, seeded_db):
        by_type = dict(app_module.counted("type"))
        assert by_type == {"scholarship": 3, "programme": 3, "research": 2}
        only_phd = dict(app_module.counted("country", "WHERE degree_level = 'PhD'"))
        assert only_phd == {"United Kingdom": 1, "Netherlands": 1}


class TestUploadFolder:
    def test_upload_folder_creates_directory_under_app_root(self, app, tmp_path, monkeypatch):
        monkeypatch.setattr(app, "root_path", str(tmp_path))
        folder = applications.upload_folder()
        assert folder.endswith("uploads")
        assert (tmp_path / "uploads").is_dir()

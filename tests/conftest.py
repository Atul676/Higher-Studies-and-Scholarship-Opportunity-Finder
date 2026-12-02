"""Shared pytest fixtures and test helpers for StudyFinder."""

from datetime import date, timedelta
from pathlib import Path
import re
import sys

import pytest
from werkzeug.security import generate_password_hash

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import app as app_module  # noqa: E402
import applications  # noqa: E402
import database  # noqa: E402


def sample_opportunities():
    """Return deterministic opportunity rows relative to today's date."""
    today = date.today()
    d_soon = (today + timedelta(days=15)).isoformat()
    d_mid = (today + timedelta(days=45)).isoformat()
    d_far = (today + timedelta(days=180)).isoformat()
    d_past = (today - timedelta(days=15)).isoformat()

    return [
        (
            "scholarship",
            "MIT Presidential Fellowship",
            "Massachusetts Institute of Technology",
            "United States",
            "Masters",
            "Computer Science",
            "Full fellowship for graduate students. SAMPLE DATA - verify.",
            "Full",
            None,
            80.0,
            7.0,
            "",
            d_soon,
            "https://web.mit.edu/",
        ),
        (
            "scholarship",
            "DAAD Development Scholarship",
            "DAAD",
            "Germany",
            "Masters",
            "Engineering",
            "Funded engineering master's in Germany.",
            "Full",
            None,
            65.0,
            6.0,
            "India",
            d_mid,
            "https://www.daad.de/en/",
        ),
        (
            "programme",
            "MSc Computer Science",
            "Technical University of Munich",
            "Germany",
            "Masters",
            "Computer Science",
            "Two-year master's programme in informatics.",
            "None",
            None,
            70.0,
            6.5,
            "",
            d_far,
            "https://www.tum.de/en/",
        ),
        (
            "programme",
            "MSc Data Science",
            "ETH Zurich",
            "Switzerland",
            "Masters",
            "Data Science",
            "Graduate programme in machine learning and statistics.",
            "Partial",
            None,
            75.0,
            7.0,
            "",
            d_soon,
            "https://ethz.ch/en.html",
        ),
        (
            "research",
            "PhD Research in Machine Learning",
            "University of Oxford",
            "United Kingdom",
            "PhD",
            "Computer Science",
            "Funded doctoral position. PLACEHOLDER - replace later.",
            "Stipend",
            2200.0,
            75.0,
            7.0,
            "",
            None,
            "https://www.ox.ac.uk/",
        ),
        (
            "scholarship",
            "Commonwealth Shared Award",
            "Commonwealth Scholarship Commission",
            "United Kingdom",
            "Any",
            "Any",
            "Open to all degree levels.",
            "Tuition waiver",
            None,
            60.0,
            6.5,
            "India,Nigeria",
            d_past,
            "https://cscuk.fcdo.gov.uk/",
        ),
        (
            "programme",
            "MEng Electrical Engineering",
            "University of Toronto",
            "Canada",
            "Masters",
            "Electrical Engineering",
            "Course-based master's degree in ECE.",
            "Tuition waiver",
            None,
            70.0,
            6.5,
            "",
            d_mid,
            "https://www.utoronto.ca/",
        ),
        (
            "research",
            "Solar Energy Doctoral Fellowship",
            "Delft University of Technology",
            "Netherlands",
            "PhD",
            "Energy",
            "Solar photovoltaics research lab.",
            "Stipend",
            2600.0,
            70.0,
            6.5,
            "",
            d_far,
            "https://www.tudelft.nl/en/",
        ),
    ]


@pytest.fixture()
def seeded_db(tmp_path, monkeypatch):
    """Create an isolated SQLite database initialized with schema.sql and sample rows."""
    db_file = tmp_path / "test.db"
    monkeypatch.setattr(database, "DB_FILE", str(db_file))

    conn = database.get_db()
    schema_sql = (REPO_ROOT / "schema.sql").read_text(encoding="utf-8")
    conn.executescript(schema_sql)
    conn.executemany(
        """
        INSERT INTO opportunities (
            type, title, institution, country, degree_level, subject,
            description, funding_type, funding_amount, min_gpa_percent,
            min_english, eligible_countries, deadline, official_url
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        sample_opportunities(),
    )
    conn.commit()
    conn.close()
    return db_file


@pytest.fixture()
def upload_dir(tmp_path, monkeypatch):
    """Provide an isolated temporary uploads directory and patch upload_folder()."""
    folder = tmp_path / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(applications, "upload_folder", lambda: str(folder))
    return folder


@pytest.fixture()
def app(seeded_db, upload_dir):
    """Configure the Flask application for isolated testing."""
    app_module.app.config.update(
        TESTING=True,
        SECRET_KEY="pytest-secret-key",
        MAX_CONTENT_LENGTH=applications.MAX_UPLOAD_BYTES + 512 * 1024,
    )
    return app_module.app


@pytest.fixture()
def client(app):
    """Unauthenticated Flask test client."""
    return app.test_client()


def extract_csrf_token(test_client, path="/login"):
    """Fetch a GET page so session['csrf_token'] is initialized and return it."""
    resp = test_client.get(path)
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', resp.get_data(as_text=True))
    if match:
        return match.group(1)
    with test_client.session_transaction() as sess:
        return sess.get("csrf_token", "")


@pytest.fixture()
def csrf_token_for():
    """Return helper callable that retrieves a valid CSRF token for a client."""
    return extract_csrf_token


@pytest.fixture()
def create_user(seeded_db):
    """Factory fixture to insert a user directly into the test database."""

    def _create(
        email="alice@example.com",
        password="Password1!",
        full_name="Alice Student",
    ):
        conn = database.get_db()
        cur = conn.execute(
            "INSERT INTO users (email, password_hash, full_name) VALUES (?, ?, ?)",
            (email.strip().lower(), generate_password_hash(password), full_name),
        )
        conn.commit()
        user_id = cur.lastrowid
        conn.close()
        return {
            "id": user_id,
            "email": email.strip().lower(),
            "password": password,
            "full_name": full_name,
        }

    return _create


def login_as(test_client, email, password):
    """Log a test client in through /login with a valid CSRF token."""
    token = extract_csrf_token(test_client, "/login")
    return test_client.post(
        "/login",
        data={"csrf_token": token, "email": email, "password": password},
        follow_redirects=False,
    )


@pytest.fixture()
def auth_client(app, create_user):
    """Authenticated Flask test client for primary test user."""
    user = create_user(
        email="alice@example.com",
        password="Password1!",
        full_name="Alice Student",
    )
    c = app.test_client()
    resp = login_as(c, user["email"], user["password"])
    assert resp.status_code == 302
    return c, user


@pytest.fixture()
def second_user_client(app, create_user):
    """Authenticated Flask test client for a second user (authorization tests)."""
    user = create_user(
        email="bob@example.com",
        password="Password2!",
        full_name="Bob Scholar",
    )
    c = app.test_client()
    resp = login_as(c, user["email"], user["password"])
    assert resp.status_code == 302
    return c, user


@pytest.fixture()
def valid_file_bytes():
    """Minimal valid header bytes for each allowed document extension."""
    return {
        ".pdf": b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n",
        ".png": b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR",
        ".jpg": b"\xff\xd8\xff\xe0\x00\x10JFIF",
        ".jpeg": b"\xff\xd8\xff\xe1\x00\x10Exif",
        ".docx": b"PK\x03\x04\x14\x00\x00\x00\x08\x00",
        ".doc": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",
    }

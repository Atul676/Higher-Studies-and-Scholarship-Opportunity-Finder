"""Integration tests for authentication, CSRF protection, and student profile routes."""

import pytest

import database
from tests.conftest import extract_csrf_token


class TestCsrfProtection:
    @pytest.mark.parametrize(
        "path",
        ["/register", "/login", "/logout", "/profile"],
    )
    def test_post_without_csrf_token_aborts_400(self, client, path):
        resp = client.post(path, data={"email": "a@b.com"})
        assert resp.status_code == 400

    def test_post_with_mismatched_csrf_token_aborts_400(self, client):
        extract_csrf_token(client, "/login")
        resp = client.post(
            "/login",
            data={"csrf_token": "wrong-token", "email": "a@b.com", "password": "x"},
        )
        assert resp.status_code == 400


class TestRegisterRoute:
    def test_get_register_renders_form(self, client):
        resp = client.get("/register")
        assert resp.status_code == 200
        assert "Create an account" in resp.get_data(as_text=True)

    def test_register_success_hashes_password_and_logs_user_in(self, client):
        token = extract_csrf_token(client, "/register")
        resp = client.post(
            "/register",
            data={
                "csrf_token": token,
                "full_name": "  Jane Doe  ",
                "email": "  Jane.Doe@Example.COM ",
                "password": "Secret1!",
                "confirm": "Secret1!",
            },
            follow_redirects=False,
        )
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/profile")

        conn = database.get_db()
        user = conn.execute("SELECT * FROM users WHERE email = ?", ("jane.doe@example.com",)).fetchone()
        conn.close()
        assert user is not None
        assert user["full_name"] == "Jane Doe"
        assert user["password_hash"] != "Secret1!"

        with client.session_transaction() as sess:
            assert sess["user_id"] == user["id"]

    def test_register_redirects_if_already_logged_in(self, auth_client):
        c, _user = auth_client
        resp = c.get("/register", follow_redirects=False)
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/")

    @pytest.mark.parametrize(
        ("full_name", "email", "password", "confirm", "expected_error"),
        [
            ("", "valid@example.com", "Secret1!", "Secret1!", "Please enter your name."),
            ("   ", "valid@example.com", "Secret1!", "Secret1!", "Please enter your name."),
            ("Jane", "invalid-email", "Secret1!", "Secret1!", "Please enter a valid email."),
            ("Jane", "no_dot@domain", "Secret1!", "Secret1!", "Please enter a valid email."),
            ("Jane", "no_at.example.com", "Secret1!", "Secret1!", "Please enter a valid email."),
            ("Jane", "valid@example.com", "Ab1!", "Ab1!", "Password must be at least 6 characters."),
            ("Jane", "valid@example.com", "lowercase1!", "lowercase1!", "Password needs at least one uppercase letter."),
            ("Jane", "valid@example.com", "NoSymbol12", "NoSymbol12", "Password needs at least one symbol"),
            ("Jane", "valid@example.com", "Secret1!", "Mismatch1!", "Passwords do not match."),
        ],
    )
    def test_register_validation_errors(
        self, client, full_name, email, password, confirm, expected_error
    ):
        token = extract_csrf_token(client, "/register")
        resp = client.post(
            "/register",
            data={
                "csrf_token": token,
                "full_name": full_name,
                "email": email,
                "password": password,
                "confirm": confirm,
            },
        )
        assert resp.status_code == 200
        assert expected_error in resp.get_data(as_text=True)

    def test_register_duplicate_email_case_insensitive_rejected(self, client, create_user):
        create_user(email="taken@example.com", password="Password1!", full_name="First")
        token = extract_csrf_token(client, "/register")
        resp = client.post(
            "/register",
            data={
                "csrf_token": token,
                "full_name": "Second",
                "email": "TAKEN@example.com",
                "password": "Password1!",
                "confirm": "Password1!",
            },
        )
        assert resp.status_code == 200
        assert "An account with this email already exists." in resp.get_data(as_text=True)


class TestLoginAndLogoutRoutes:
    def test_login_success_and_safe_next_redirect(self, client, create_user):
        create_user(email="user@example.com", password="Password1!", full_name="Alice")
        token = extract_csrf_token(client, "/login")
        resp = client.post(
            "/login",
            data={
                "csrf_token": token,
                "email": " USER@Example.com ",
                "password": "Password1!",
                "next": "/applications",
            },
            follow_redirects=False,
        )
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/applications")

    def test_login_ignores_unsafe_next_redirect(self, client, create_user):
        create_user(email="user@example.com", password="Password1!", full_name="Alice")
        token = extract_csrf_token(client, "/login")
        resp = client.post(
            "/login",
            data={
                "csrf_token": token,
                "email": "user@example.com",
                "password": "Password1!",
                "next": "//evil.example.com/phish",
            },
            follow_redirects=False,
        )
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/")

    @pytest.mark.parametrize(
        ("email", "password"),
        [
            ("alice@example.com", "WrongPass1!"),
            ("nobody@example.com", "Password1!"),
            ("", ""),
        ],
    )
    def test_login_invalid_credentials_show_generic_error(
        self, client, create_user, email, password
    ):
        create_user(email="alice@example.com", password="Password1!", full_name="Alice")
        token = extract_csrf_token(client, "/login")
        resp = client.post(
            "/login",
            data={"csrf_token": token, "email": email, "password": password},
        )
        assert resp.status_code == 200
        assert "Wrong email or password." in resp.get_data(as_text=True)
        with client.session_transaction() as sess:
            assert "user_id" not in sess

    def test_login_redirects_when_already_authenticated(self, auth_client):
        c, _user = auth_client
        resp = c.get("/login", follow_redirects=False)
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/")

    def test_logout_clears_session_and_redirects_home(self, auth_client):
        c, _user = auth_client
        token = extract_csrf_token(c, "/profile")
        resp = c.post("/logout", data={"csrf_token": token}, follow_redirects=False)
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/")
        with c.session_transaction() as sess:
            assert "user_id" not in sess


class TestProfileRoute:
    def test_profile_requires_login(self, client):
        resp = client.get("/profile", follow_redirects=False)
        assert resp.status_code == 302
        assert "/login?next=/profile" in resp.headers["Location"]

    def test_profile_create_and_update_with_other_programme(self, auth_client):
        c, user = auth_client
        token = extract_csrf_token(c, "/profile")
        resp = c.post(
            "/profile",
            data={
                "csrf_token": token,
                "undergraduate_program": "Computer Science",
                "intended_degree": "Masters",
                "field_of_study": "Artificial Intelligence",
                "gpa_percent": "87.5",
                "english_score": "7.5",
                "citizenship": "India",
                "target_country": "Germany",
            },
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert "Profile saved." in resp.get_data(as_text=True)

        # Update with "Other" programme
        token = extract_csrf_token(c, "/profile")
        resp2 = c.post(
            "/profile",
            data={
                "csrf_token": token,
                "undergraduate_program": "Other",
                "undergraduate_program_other": "Mechatronics",
                "intended_degree": "PhD",
                "field_of_study": "Robotics",
                "gpa_percent": "95.0",
                "english_score": "8.0",
                "citizenship": "India",
                "target_country": "Switzerland",
            },
            follow_redirects=True,
        )
        assert resp2.status_code == 200

        conn = database.get_db()
        rows = conn.execute(
            "SELECT * FROM student_profiles WHERE user_id = ?", (user["id"],)
        ).fetchall()
        conn.close()
        assert len(rows) == 1
        assert rows[0]["undergraduate_program"] == "Mechatronics"
        assert rows[0]["intended_degree"] == "PhD"
        assert rows[0]["gpa_percent"] == 95.0
        assert rows[0]["english_score"] == 8.0
        assert rows[0]["target_country"] == "Switzerland"

    @pytest.mark.parametrize(
        ("raw_gpa", "expected_stored"),
        [
            ("0", 0.0),
            ("100", 100.0),
            ("0.0", 0.0),
            ("100.0", 100.0),
            ("82.5", 82.5),
            ("", None),
        ],
    )
    def test_profile_cgpa_valid_boundaries(self, auth_client, raw_gpa, expected_stored):
        c, user = auth_client
        token = extract_csrf_token(c, "/profile")
        resp = c.post(
            "/profile",
            data={"csrf_token": token, "gpa_percent": raw_gpa},
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert "Profile saved." in resp.get_data(as_text=True)

        conn = database.get_db()
        row = conn.execute(
            "SELECT gpa_percent FROM student_profiles WHERE user_id = ?", (user["id"],)
        ).fetchone()
        conn.close()
        assert row["gpa_percent"] == expected_stored

    @pytest.mark.parametrize(
        ("bad_gpa", "expected_msg"),
        [
            ("abc", "CGPA must be a number."),
            ("   ", "CGPA must be a number."),
            ("-0.01", "CGPA must be between 0 and 100."),
            ("100.01", "CGPA must be between 0 and 100."),
            ("nan", "CGPA must be between 0 and 100."),
            ("inf", "CGPA must be between 0 and 100."),
        ],
    )
    def test_profile_cgpa_invalid_inputs(self, auth_client, bad_gpa, expected_msg):
        c, user = auth_client
        token = extract_csrf_token(c, "/profile")
        resp = c.post(
            "/profile",
            data={"csrf_token": token, "gpa_percent": bad_gpa},
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert expected_msg in resp.get_data(as_text=True)

        conn = database.get_db()
        row = conn.execute(
            "SELECT * FROM student_profiles WHERE user_id = ?", (user["id"],)
        ).fetchone()
        conn.close()
        assert row is None

    @pytest.mark.parametrize(
        ("raw_ielts", "expected_stored"),
        [
            ("0", 0.0),
            ("6.5", 6.5),
            ("9", 9.0),
            ("9.0", 9.0),
            ("", None),
        ],
    )
    def test_profile_ielts_valid_boundaries(self, auth_client, raw_ielts, expected_stored):
        c, user = auth_client
        token = extract_csrf_token(c, "/profile")
        resp = c.post(
            "/profile",
            data={"csrf_token": token, "english_score": raw_ielts},
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert "Profile saved." in resp.get_data(as_text=True)

        conn = database.get_db()
        row = conn.execute(
            "SELECT english_score FROM student_profiles WHERE user_id = ?", (user["id"],)
        ).fetchone()
        conn.close()
        assert row["english_score"] == expected_stored

    @pytest.mark.parametrize(
        ("bad_ielts", "expected_msg"),
        [
            ("abc", "IELTS score must be a number."),
            ("   ", "IELTS score must be a number."),
            ("-0.5", "IELTS score must be between 0 and 9."),
            ("9.5", "IELTS score must be between 0 and 9."),
            ("nan", "IELTS score must be between 0 and 9."),
            ("inf", "IELTS score must be between 0 and 9."),
        ],
    )
    def test_profile_ielts_invalid_inputs(self, auth_client, bad_ielts, expected_msg):
        c, user = auth_client
        token = extract_csrf_token(c, "/profile")
        resp = c.post(
            "/profile",
            data={"csrf_token": token, "english_score": bad_ielts},
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert expected_msg in resp.get_data(as_text=True)

        conn = database.get_db()
        row = conn.execute(
            "SELECT * FROM student_profiles WHERE user_id = ?", (user["id"],)
        ).fetchone()
        conn.close()
        assert row is None

    def test_profile_migrates_legacy_table_missing_new_columns(self, auth_client):
        c, _user = auth_client
        conn = database.get_db()
        conn.executescript(
            """
            DROP TABLE student_profiles;
            CREATE TABLE student_profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE REFERENCES users(id),
                current_degree TEXT,
                field_of_study TEXT,
                gpa_percent REAL,
                citizenship TEXT,
                target_country TEXT
            );
            """
        )
        conn.close()

        resp = c.get("/profile")
        assert resp.status_code == 200

        conn = database.get_db()
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(student_profiles)")}
        conn.close()
        assert {"undergraduate_program", "intended_degree", "english_score"}.issubset(cols)

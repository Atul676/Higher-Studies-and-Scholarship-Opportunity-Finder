"""Integration tests for saved applications, status updates, and document uploads."""

import html
import io
import os

import pytest

import applications
import database
from tests.conftest import extract_csrf_token


def _save_opportunity(client, opp_id=1, next_url="/search"):
    token = extract_csrf_token(client, "/applications")
    return client.post(
        f"/opportunity/{opp_id}/save",
        data={"csrf_token": token, "next": next_url},
        follow_redirects=False,
    )


def _upload_doc(client, doc_type="resume", filename="cv.pdf", payload=b"%PDF-1.4\nbody"):
    token = extract_csrf_token(client, "/documents")
    data = {"csrf_token": token, "doc_type": doc_type}
    if filename is not None:
        data["file"] = (io.BytesIO(payload), filename)
    return client.post(
        "/documents/upload",
        data=data,
        content_type="multipart/form-data",
        follow_redirects=True,
    )


class TestLoginGuards:
    @pytest.mark.parametrize(
        ("method", "path"),
        [
            ("GET", "/applications"),
            ("GET", "/applications/1"),
            ("GET", "/documents"),
            ("GET", "/documents/1/download"),
        ],
    )
    def test_protected_get_routes_redirect_to_login(self, client, method, path):
        resp = client.open(path, method=method, follow_redirects=False)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]

    @pytest.mark.parametrize(
        "path",
        [
            "/opportunity/1/save",
            "/applications/1/update",
            "/applications/1/remove",
            "/applications/1/attach",
            "/applications/1/detach",
            "/documents/upload",
            "/documents/1/delete",
        ],
    )
    def test_protected_post_routes_redirect_to_login_with_csrf(self, client, path):
        token = extract_csrf_token(client, "/login")
        resp = client.post(path, data={"csrf_token": token}, follow_redirects=False)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]


class TestApplicationsLifecycle:
    def test_save_list_filter_update_and_remove_application(self, auth_client):
        c, user = auth_client

        # Save opportunity 1
        resp = _save_opportunity(c, opp_id=1, next_url="/opportunity/1")
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/opportunity/1")

        # Duplicate save is idempotent
        token = extract_csrf_token(c, "/applications")
        dup = c.post(
            "/opportunity/1/save",
            data={"csrf_token": token, "next": "/applications"},
            follow_redirects=True,
        )
        assert "already in your applications" in dup.get_data(as_text=True)

        # Verify single row created
        conn = database.get_db()
        app_row = conn.execute(
            "SELECT * FROM applications WHERE user_id = ? AND opportunity_id = 1",
            (user["id"],),
        ).fetchone()
        conn.close()
        assert app_row is not None
        assert app_row["status"] == "Interested"
        app_id = app_row["id"]

        # Update status and notes (exact boundary: 2000 chars)
        max_notes = "x" * applications.MAX_NOTES_LENGTH
        token = extract_csrf_token(c, f"/applications/{app_id}")
        upd = c.post(
            f"/applications/{app_id}/update",
            data={"csrf_token": token, "status": "Submitted", "notes": f"  {max_notes}  "},
            follow_redirects=True,
        )
        assert upd.status_code == 200
        assert "Application updated." in upd.get_data(as_text=True)

        # Filter list by status
        filtered = c.get("/applications?status=Submitted")
        assert "MIT Presidential Fellowship" in filtered.get_data(as_text=True)
        empty_filter = c.get("/applications?status=Accepted")
        assert 'No applications with the status "Accepted"' in empty_filter.get_data(as_text=True)

        # Remove application
        token = extract_csrf_token(c, f"/applications/{app_id}")
        rem = c.post(
            f"/applications/{app_id}/remove",
            data={"csrf_token": token},
            follow_redirects=True,
        )
        assert rem.status_code == 200
        assert "Removed from your applications." in rem.get_data(as_text=True)

        assert c.get(f"/applications/{app_id}").status_code == 404

    def test_save_nonexistent_opportunity_returns_404(self, auth_client):
        c, _user = auth_client
        resp = _save_opportunity(c, opp_id=99999)
        assert resp.status_code == 404

    @pytest.mark.parametrize(
        ("status", "notes", "expected_msg"),
        [
            ("InvalidStatus", "Note", "Please choose a valid status."),
            ("", "Note", "Please choose a valid status."),
            ("Preparing", "a" * (applications.MAX_NOTES_LENGTH + 1), f"Notes can be at most {applications.MAX_NOTES_LENGTH} characters."),
        ],
    )
    def test_update_application_rejects_invalid_status_or_long_notes(
        self, auth_client, status, notes, expected_msg
    ):
        c, user = auth_client
        _save_opportunity(c, opp_id=1)
        conn = database.get_db()
        app_id = conn.execute(
            "SELECT id FROM applications WHERE user_id = ?", (user["id"],)
        ).fetchone()["id"]
        conn.close()

        token = extract_csrf_token(c, f"/applications/{app_id}")
        resp = c.post(
            f"/applications/{app_id}/update",
            data={"csrf_token": token, "status": status, "notes": notes},
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert expected_msg in resp.get_data(as_text=True)

    def test_application_ownership_isolation_returns_404(self, auth_client, second_user_client):
        c1, user1 = auth_client
        c2, _user2 = second_user_client

        _save_opportunity(c1, opp_id=1)
        conn = database.get_db()
        app_id = conn.execute(
            "SELECT id FROM applications WHERE user_id = ?", (user1["id"],)
        ).fetchone()["id"]
        conn.close()

        assert c2.get(f"/applications/{app_id}").status_code == 404
        token2 = extract_csrf_token(c2, "/applications")
        assert (
            c2.post(
                f"/applications/{app_id}/update",
                data={"csrf_token": token2, "status": "Accepted", "notes": "hack"},
            ).status_code
            == 404
        )
        assert (
            c2.post(f"/applications/{app_id}/remove", data={"csrf_token": token2}).status_code
            == 404
        )


class TestDocumentsAndAttachments:
    @pytest.mark.parametrize("ext", [".pdf", ".png", ".jpg", ".jpeg", ".docx", ".doc"])
    def test_upload_valid_document_types_and_download_delete(
        self, auth_client, upload_dir, valid_file_bytes, ext
    ):
        c, user = auth_client
        payload = valid_file_bytes[ext]
        filename = f"my_file{ext.upper()}"  # also verifies case-insensitive extension handling

        resp = _upload_doc(c, doc_type="transcript", filename=filename, payload=payload)
        assert resp.status_code == 200
        assert "Document uploaded." in resp.get_data(as_text=True)

        conn = database.get_db()
        doc = conn.execute(
            "SELECT * FROM documents WHERE user_id = ?", (user["id"],)
        ).fetchone()
        conn.close()
        assert doc is not None
        assert doc["doc_type"] == "transcript"
        assert doc["original_name"] == filename
        assert doc["stored_name"] != filename
        assert doc["stored_name"].endswith(ext)
        stored_path = upload_dir / doc["stored_name"]
        assert stored_path.is_file()
        assert stored_path.read_bytes() == payload

        # Download
        with c.get(f"/documents/{doc['id']}/download") as dl:
            assert dl.status_code == 200
            assert dl.data == payload
            assert filename in dl.headers.get("Content-Disposition", "")

        # Delete removes both DB record and disk file
        token = extract_csrf_token(c, "/documents")
        dele = c.post(
            f"/documents/{doc['id']}/delete",
            data={"csrf_token": token},
            follow_redirects=True,
        )
        assert dele.status_code == 200
        assert "Document deleted." in dele.get_data(as_text=True)
        assert not stored_path.exists()

    def test_upload_rejects_invalid_doc_type(self, auth_client):
        c, _user = auth_client
        resp = _upload_doc(c, doc_type="passport", filename="cv.pdf", payload=b"%PDF-1.4")
        assert "Please choose what kind of document this is." in resp.get_data(as_text=True)

    def test_upload_rejects_missing_or_empty_filename(self, auth_client):
        c, _user = auth_client
        resp_missing = _upload_doc(c, doc_type="resume", filename=None)
        assert "Please choose a file to upload." in resp_missing.get_data(as_text=True)

        resp_blank = _upload_doc(c, doc_type="resume", filename="", payload=b"%PDF-1.4")
        assert "Please choose a file to upload." in resp_blank.get_data(as_text=True)

    @pytest.mark.parametrize("bad_name", ["notes.txt", "script.py", ".pdf", "noext", "image.svg"])
    def test_upload_rejects_disallowed_extensions(self, auth_client, bad_name):
        c, _user = auth_client
        resp = _upload_doc(c, doc_type="sop", filename=bad_name, payload=b"%PDF-1.4")
        assert "Only PDF, DOC, DOCX, PNG and JPG files are allowed." in resp.get_data(as_text=True)

    def test_upload_rejects_empty_file(self, auth_client):
        c, _user = auth_client
        resp = _upload_doc(c, doc_type="resume", filename="empty.pdf", payload=b"")
        assert "That file is empty." in resp.get_data(as_text=True)

    @pytest.mark.parametrize(
        ("filename", "corrupted_bytes"),
        [
            ("fake.pdf", b"NOT_A_PDF_HEADER"),
            ("fake.png", b"%PDF-1.4"),
            ("fake.jpg", b"\x89PNG\r\n\x1a\n"),
            ("fake.docx", b"plain text pretending to be docx"),
            ("fake.doc", b"PK\x03\x04"),
        ],
    )
    def test_upload_rejects_corrupted_or_spoofed_magic_bytes(
        self, auth_client, filename, corrupted_bytes
    ):
        c, _user = auth_client
        resp = _upload_doc(c, doc_type="resume", filename=filename, payload=corrupted_bytes)
        assert "That file's contents do not match its type." in html.unescape(
            resp.get_data(as_text=True)
        )

    def test_upload_rejects_file_over_5mb_limit(self, auth_client):
        c, _user = auth_client
        too_big = b"%PDF" + (b"0" * (applications.MAX_UPLOAD_BYTES - 3))
        assert len(too_big) == applications.MAX_UPLOAD_BYTES + 1
        resp = _upload_doc(c, doc_type="resume", filename="big.pdf", payload=too_big)
        assert "That file is too large. The limit is 5 MB." in resp.get_data(as_text=True)

    def test_upload_exceeding_max_content_length_triggers_413_handler(self, auth_client):
        c, _user = auth_client
        huge = b"%PDF" + (b"0" * (applications.MAX_UPLOAD_BYTES + 600 * 1024))
        resp = _upload_doc(c, doc_type="resume", filename="huge.pdf", payload=huge)
        assert resp.status_code == 200
        assert "That file is too large. The limit is 5 MB." in resp.get_data(as_text=True)

    def test_attach_detach_and_cross_user_isolation(
        self, auth_client, second_user_client, upload_dir, valid_file_bytes
    ):
        c1, user1 = auth_client
        c2, user2 = second_user_client

        # User 1 saves an application and uploads a document
        _save_opportunity(c1, opp_id=1)
        _upload_doc(c1, doc_type="resume", filename="alice_cv.pdf", payload=valid_file_bytes[".pdf"])

        conn = database.get_db()
        app1_id = conn.execute(
            "SELECT id FROM applications WHERE user_id = ?", (user1["id"],)
        ).fetchone()["id"]
        doc1_id = conn.execute(
            "SELECT id FROM documents WHERE user_id = ?", (user1["id"],)
        ).fetchone()["id"]
        conn.close()

        # Missing or non-int document_id aborts 400
        token1 = extract_csrf_token(c1, f"/applications/{app1_id}")
        assert (
            c1.post(f"/applications/{app1_id}/attach", data={"csrf_token": token1}).status_code
            == 400
        )
        assert (
            c1.post(
                f"/applications/{app1_id}/attach",
                data={"csrf_token": token1, "document_id": "abc"},
            ).status_code
            == 400
        )
        assert (
            c1.post(f"/applications/{app1_id}/detach", data={"csrf_token": token1}).status_code
            == 400
        )

        # Attach & duplicate attach
        att = c1.post(
            f"/applications/{app1_id}/attach",
            data={"csrf_token": token1, "document_id": str(doc1_id)},
            follow_redirects=True,
        )
        assert att.status_code == 200
        assert "Document attached." in att.get_data(as_text=True)

        att_dup = c1.post(
            f"/applications/{app1_id}/attach",
            data={"csrf_token": token1, "document_id": str(doc1_id)},
            follow_redirects=True,
        )
        assert att_dup.status_code == 200

        # User 2 cannot download, delete, or attach User 1's document
        assert c2.get(f"/documents/{doc1_id}/download").status_code == 404
        token2 = extract_csrf_token(c2, "/documents")
        assert c2.post(f"/documents/{doc1_id}/delete", data={"csrf_token": token2}).status_code == 404

        _save_opportunity(c2, opp_id=2)
        conn = database.get_db()
        app2_id = conn.execute(
            "SELECT id FROM applications WHERE user_id = ?", (user2["id"],)
        ).fetchone()["id"]
        conn.close()
        assert (
            c2.post(
                f"/applications/{app2_id}/attach",
                data={"csrf_token": token2, "document_id": str(doc1_id)},
            ).status_code
            == 404
        )

        # Detach succeeds while keeping the document
        det = c1.post(
            f"/applications/{app1_id}/detach",
            data={"csrf_token": token1, "document_id": str(doc1_id)},
            follow_redirects=True,
        )
        assert det.status_code == 200
        assert "Document detached." in det.get_data(as_text=True)
        with c1.get(f"/documents/{doc1_id}/download") as dl:
            assert dl.status_code == 200

    def test_download_and_delete_when_disk_file_missing(
        self, auth_client, upload_dir, valid_file_bytes
    ):
        c, user = auth_client
        _upload_doc(c, doc_type="sop", filename="sop.pdf", payload=valid_file_bytes[".pdf"])

        conn = database.get_db()
        doc = conn.execute("SELECT * FROM documents WHERE user_id = ?", (user["id"],)).fetchone()
        conn.close()

        os.remove(upload_dir / doc["stored_name"])
        assert c.get(f"/documents/{doc['id']}/download").status_code == 404

        token = extract_csrf_token(c, "/documents")
        resp = c.post(
            f"/documents/{doc['id']}/delete",
            data={"csrf_token": token},
            follow_redirects=True,
        )
        assert resp.status_code == 200
        assert "Document deleted." in resp.get_data(as_text=True)

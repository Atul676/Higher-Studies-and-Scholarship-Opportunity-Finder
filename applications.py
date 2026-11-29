"""Saved opportunities, application tracking and document uploads."""
import os
import secrets

from flask import (Blueprint, abort, current_app, flash, g, redirect,
                   render_template, request, send_from_directory, url_for)
from werkzeug.utils import secure_filename

from auth import login_required, safe_next
from database import get_db

applications_bp = Blueprint("applications", __name__)

STATUSES = ["Interested", "Preparing", "Submitted", "Accepted", "Rejected"]
DOC_TYPES = {"resume": "Resume / CV", "transcript": "Transcript",
             "recommendation": "Recommendation letter", "sop": "Statement of purpose"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024        # 5 MB per file
MAX_NOTES_LENGTH = 2000

# Allowed extension -> the first bytes a real file of that type starts with.
SIGNATURES = {
    ".pdf": (b"%PDF",),
    ".png": (b"\x89PNG",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".docx": (b"PK\x03\x04",),
    ".doc": (b"\xd0\xcf\x11\xe0",),
}


@applications_bp.record_once
def _configure(state):
    """Hard limit on the size of any request, so huge uploads are rejected early."""
    state.app.config.setdefault("MAX_CONTENT_LENGTH", MAX_UPLOAD_BYTES + 512 * 1024)


@applications_bp.app_errorhandler(413)
def too_large(_error):
    flash("That file is too large. The limit is 5 MB.", "danger")
    return redirect(url_for("applications.documents"))


@applications_bp.app_context_processor
def inject_saved():
    """Templates can ask: is this opportunity saved? ('saved_ids' is a set of ids)."""
    if g.get("user") is None:
        return {"saved_ids": set()}
    conn = get_db()
    rows = conn.execute("SELECT opportunity_id FROM applications WHERE user_id = ?",
                        (g.user["id"],)).fetchall()
    conn.close()
    return {"saved_ids": {r["opportunity_id"] for r in rows},
            "statuses": STATUSES, "doc_types": DOC_TYPES}


def upload_folder():
    folder = os.path.join(current_app.root_path, "uploads")
    os.makedirs(folder, exist_ok=True)
    return folder


def own_application(conn, app_id):
    """The application, but only if it belongs to the logged-in user (else 404)."""
    row = conn.execute(
        "SELECT a.*, o.title, o.institution, o.country, o.deadline, o.official_url "
        "FROM applications a JOIN opportunities o ON o.id = a.opportunity_id "
        "WHERE a.id = ? AND a.user_id = ?", (app_id, g.user["id"])).fetchone()
    if row is None:
        conn.close()
        abort(404)
    return row


def own_document(conn, doc_id):
    """The document, but only if it belongs to the logged-in user (else 404)."""
    row = conn.execute("SELECT * FROM documents WHERE id = ? AND user_id = ?",
                       (doc_id, g.user["id"])).fetchone()
    if row is None:
        conn.close()
        abort(404)
    return row


# ---------- saved opportunities / applications ----------

@applications_bp.route("/opportunity/<int:opp_id>/save", methods=["POST"])
@login_required
def save(opp_id):
    conn = get_db()
    opp = conn.execute("SELECT id, title FROM opportunities WHERE id = ?", (opp_id,)).fetchone()
    if opp is None:
        conn.close()
        abort(404)
    cur = conn.execute(
        "INSERT OR IGNORE INTO applications (user_id, opportunity_id) VALUES (?, ?)",
        (g.user["id"], opp_id))
    conn.commit()
    conn.close()
    if cur.rowcount:
        flash(f"Saved \"{opp['title']}\" to your applications.", "success")
    else:
        flash("This opportunity is already in your applications.", "info")
    return redirect(safe_next(request.form.get("next", "")))


@applications_bp.route("/applications")
@login_required
def list_applications():
    status = request.args.get("status", "")
    conn = get_db()
    sql = ("SELECT a.id, a.status, a.notes, o.title, o.institution, o.country, o.deadline, o.type "
           "FROM applications a JOIN opportunities o ON o.id = a.opportunity_id "
           "WHERE a.user_id = ?")
    params = [g.user["id"]]
    if status in STATUSES:
        sql += " AND a.status = ?"
        params.append(status)
    sql += " ORDER BY o.deadline IS NULL, o.deadline"
    rows = conn.execute(sql, params).fetchall()
    counts = {r["status"]: r["n"] for r in conn.execute(
        "SELECT status, COUNT(*) AS n FROM applications WHERE user_id = ? GROUP BY status",
        (g.user["id"],)).fetchall()}
    conn.close()
    return render_template("applications.html", rows=rows, counts=counts,
                           total=sum(counts.values()), current=status)


@applications_bp.route("/applications/<int:app_id>")
@login_required
def application_detail(app_id):
    conn = get_db()
    application = own_application(conn, app_id)
    attached = conn.execute(
        "SELECT d.* FROM documents d JOIN application_documents ad ON ad.document_id = d.id "
        "WHERE ad.application_id = ? AND d.user_id = ? ORDER BY d.doc_type",
        (app_id, g.user["id"])).fetchall()
    attached_ids = {d["id"] for d in attached}
    available = [d for d in conn.execute(
        "SELECT * FROM documents WHERE user_id = ? ORDER BY doc_type, id",
        (g.user["id"],)).fetchall() if d["id"] not in attached_ids]
    conn.close()
    return render_template("application_detail.html", a=application,
                           attached=attached, available=available)


@applications_bp.route("/applications/<int:app_id>/update", methods=["POST"])
@login_required
def update_application(app_id):
    status = request.form.get("status", "")
    notes = request.form.get("notes", "").strip()
    if status not in STATUSES:
        flash("Please choose a valid status.", "danger")
    elif len(notes) > MAX_NOTES_LENGTH:
        flash(f"Notes can be at most {MAX_NOTES_LENGTH} characters.", "danger")
    else:
        conn = get_db()
        own_application(conn, app_id)       # 404 unless it is yours
        conn.execute("UPDATE applications SET status = ?, notes = ? WHERE id = ? AND user_id = ?",
                     (status, notes or None, app_id, g.user["id"]))
        conn.commit()
        conn.close()
        flash("Application updated.", "success")
    return redirect(url_for("applications.application_detail", app_id=app_id))


@applications_bp.route("/applications/<int:app_id>/remove", methods=["POST"])
@login_required
def remove_application(app_id):
    conn = get_db()
    own_application(conn, app_id)
    conn.execute("DELETE FROM application_documents WHERE application_id = ?", (app_id,))
    conn.execute("DELETE FROM applications WHERE id = ? AND user_id = ?", (app_id, g.user["id"]))
    conn.commit()
    conn.close()
    flash("Removed from your applications. Your documents were kept.", "info")
    return redirect(url_for("applications.list_applications"))


# ---------- documents ----------

@applications_bp.route("/documents")
@login_required
def documents():
    conn = get_db()
    rows = conn.execute("SELECT * FROM documents WHERE user_id = ? ORDER BY doc_type, id DESC",
                        (g.user["id"],)).fetchall()
    conn.close()
    return render_template("documents.html", docs=rows)


@applications_bp.route("/documents/upload", methods=["POST"])
@login_required
def upload_document():
    doc_type = request.form.get("doc_type", "")
    file = request.files.get("file")
    back = redirect(url_for("applications.documents"))

    if doc_type not in DOC_TYPES:
        flash("Please choose what kind of document this is.", "danger")
        return back
    if file is None or not file.filename:
        flash("Please choose a file to upload.", "danger")
        return back

    original = secure_filename(file.filename) or "document"
    ext = os.path.splitext(original)[1].lower()
    if ext not in SIGNATURES:
        flash("Only PDF, DOC, DOCX, PNG and JPG files are allowed.", "danger")
        return back

    data = file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        flash("That file is too large. The limit is 5 MB.", "danger")
        return back
    if not data:
        flash("That file is empty.", "danger")
        return back
    if not data.startswith(SIGNATURES[ext]):
        flash("That file's contents do not match its type.", "danger")
        return back

    stored = secrets.token_hex(16) + ext        # random name; the user's filename is never used on disk
    with open(os.path.join(upload_folder(), stored), "wb") as out:
        out.write(data)

    conn = get_db()
    conn.execute("INSERT INTO documents (user_id, doc_type, original_name, stored_name) "
                 "VALUES (?, ?, ?, ?)", (g.user["id"], doc_type, original, stored))
    conn.commit()
    conn.close()
    flash("Document uploaded.", "success")
    return back


@applications_bp.route("/documents/<int:doc_id>/download")
@login_required
def download_document(doc_id):
    conn = get_db()
    doc = own_document(conn, doc_id)
    conn.close()
    return send_from_directory(upload_folder(), doc["stored_name"], as_attachment=True,
                               download_name=doc["original_name"])


@applications_bp.route("/documents/<int:doc_id>/delete", methods=["POST"])
@login_required
def delete_document(doc_id):
    conn = get_db()
    doc = own_document(conn, doc_id)
    conn.execute("DELETE FROM application_documents WHERE document_id = ?", (doc_id,))
    conn.execute("DELETE FROM documents WHERE id = ? AND user_id = ?", (doc_id, g.user["id"]))
    conn.commit()
    conn.close()
    try:
        os.remove(os.path.join(upload_folder(), doc["stored_name"]))
    except OSError:
        pass
    flash("Document deleted.", "info")
    return redirect(url_for("applications.documents"))


@applications_bp.route("/applications/<int:app_id>/attach", methods=["POST"])
@login_required
def attach_document(app_id):
    conn = get_db()
    own_application(conn, app_id)
    doc_id = request.form.get("document_id", type=int)
    if doc_id is None:
        conn.close()
        abort(400)
    own_document(conn, doc_id)              # both must be yours
    conn.execute("INSERT OR IGNORE INTO application_documents (application_id, document_id) "
                 "VALUES (?, ?)", (app_id, doc_id))
    conn.commit()
    conn.close()
    flash("Document attached.", "success")
    return redirect(url_for("applications.application_detail", app_id=app_id))


@applications_bp.route("/applications/<int:app_id>/detach", methods=["POST"])
@login_required
def detach_document(app_id):
    conn = get_db()
    own_application(conn, app_id)
    doc_id = request.form.get("document_id", type=int)
    if doc_id is None:
        conn.close()
        abort(400)
    conn.execute("DELETE FROM application_documents WHERE application_id = ? AND document_id = ?",
                 (app_id, doc_id))
    conn.commit()
    conn.close()
    flash("Document detached.", "info")
    return redirect(url_for("applications.application_detail", app_id=app_id))

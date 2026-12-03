import csv
import json
import os
import re
import zlib
from datetime import date

from flask import Flask, abort, g, render_template, request

import database
from database import country_counts, get_db
from applications import applications_bp
from auth import auth_bp

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY') or 'studyfinder-development-key-change-before-deploy'
app.register_blueprint(auth_bp)
app.register_blueprint(applications_bp)

PER_PAGE = 6
DATA_LAST_UPDATED = "27 Nov 2026"      # change when you edit the CSV
_SYNCED_CSV_MTIME = None


def sync_opportunities_from_csv():
    """Keep the live opportunities table synced with data/opportunities.csv without wiping users/applications."""
    global _SYNCED_CSV_MTIME
    if app.config.get("TESTING") or database.DB_FILE != "app.db":
        return

    csv_path = os.path.join(app.root_path, "data", "opportunities.csv")
    if not os.path.exists(csv_path):
        return
    mtime = os.path.getmtime(csv_path)
    if _SYNCED_CSV_MTIME == mtime:
        return

    cols = [
        "type", "title", "institution", "country", "degree_level", "subject",
        "description", "funding_type", "funding_amount", "min_gpa_percent",
        "min_english", "eligible_countries", "deadline", "official_url",
    ]
    num_cols = {"funding_amount", "min_gpa_percent", "min_english"}

    conn = get_db()
    has_table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='opportunities'"
    ).fetchone()
    if not has_table:
        schema_path = os.path.join(app.root_path, "schema.sql")
        with open(schema_path, encoding="utf-8") as sf:
            conn.executescript(sf.read())

    existing = {
        (r["title"], r["institution"]): r["id"]
        for r in conn.execute("SELECT id, title, institution FROM opportunities").fetchall()
    }
    csv_keys = set()
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            vals = []
            for c in cols:
                v = row[c].strip()
                if v == "":
                    v = None
                elif c in num_cols:
                    try:
                        v = float(v)
                    except ValueError:
                        m = re.match(r"[-+]?\d+(?:\.\d+)?", v)
                        v = float(m.group(0)) if m else None
                vals.append(v)
            key = (vals[1], vals[2])
            csv_keys.add(key)
            if key in existing:
                conn.execute(
                    f"UPDATE opportunities SET {', '.join(f'{c}=?' for c in cols)} WHERE id=?",
                    vals + [existing[key]],
                )
            else:
                conn.execute(
                    f"INSERT INTO opportunities ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                    vals,
                )
    for key, opp_id in existing.items():
        if key not in csv_keys:
            conn.execute(
                "DELETE FROM opportunities WHERE id = ? AND id NOT IN (SELECT opportunity_id FROM applications)",
                (opp_id,),
            )
    conn.commit()
    conn.close()
    _SYNCED_CSV_MTIME = mtime


@app.before_request
def _ensure_csv_loaded():
    sync_opportunities_from_csv()


# ---------- small helpers used by templates ----------

# Country name (as written in the CSV and on the map) -> ISO 3166-1 alpha-2 code, used for flag images.
ISO = {
    "Afghanistan": "af", "Albania": "al", "Algeria": "dz", "Argentina": "ar", "Armenia": "am", "Australia": "au",
    "Austria": "at", "Azerbaijan": "az", "Bahrain": "bh", "Bangladesh": "bd", "Belarus": "by", "Belgium": "be",
    "Bhutan": "bt", "Bolivia": "bo", "Bosnia and Herz.": "ba", "Brazil": "br", "Bulgaria": "bg", "Cambodia": "kh",
    "Cameroon": "cm", "Canada": "ca", "Chile": "cl", "China": "cn", "Colombia": "co", "Costa Rica": "cr",
    "Croatia": "hr", "Cuba": "cu", "Cyprus": "cy", "Czechia": "cz", "Denmark": "dk", "Ecuador": "ec", "Egypt": "eg",
    "Estonia": "ee", "Ethiopia": "et", "Europe": "eu", "Finland": "fi", "France": "fr", "Georgia": "ge",
    "Germany": "de", "Ghana": "gh", "Greece": "gr", "Hungary": "hu", "Iceland": "is", "India": "in",
    "Indonesia": "id", "Iran": "ir", "Iraq": "iq", "Ireland": "ie", "Israel": "il", "Italy": "it",
    "Japan": "jp", "Jordan": "jo", "Kazakhstan": "kz", "Kenya": "ke", "Kuwait": "kw", "Latvia": "lv",
    "Lebanon": "lb", "Lithuania": "lt", "Luxembourg": "lu", "Malaysia": "my", "Malta": "mt", "Mexico": "mx",
    "Morocco": "ma", "Myanmar": "mm", "Nepal": "np", "Netherlands": "nl", "New Zealand": "nz", "Nigeria": "ng",
    "North Korea": "kp", "Norway": "no", "Oman": "om", "Pakistan": "pk", "Peru": "pe", "Philippines": "ph",
    "Poland": "pl", "Portugal": "pt", "Qatar": "qa", "Romania": "ro", "Russia": "ru", "Saudi Arabia": "sa",
    "Serbia": "rs", "Singapore": "sg", "Slovakia": "sk", "Slovenia": "si", "South Africa": "za",
    "South Korea": "kr", "Spain": "es", "Sri Lanka": "lk", "Sweden": "se", "Switzerland": "ch", "Taiwan": "tw",
    "Tanzania": "tz", "Thailand": "th", "Tunisia": "tn", "Turkey": "tr", "Uganda": "ug", "Ukraine": "ua",
    "United Arab Emirates": "ae", "United Kingdom": "gb", "United States": "us", "Uruguay": "uy",
    "Uzbekistan": "uz", "Vietnam": "vn", "Zambia": "zm", "Zimbabwe": "zw",
}


def flag_url(country, width=80):
    """Flag image from flagcdn.com. width must be one of 20, 40, 80, 160, 320, 640."""
    code = ISO.get(country)
    return f"https://flagcdn.com/w{width}/{code}.png" if code else None


# data/university_images.json: institution -> {"image": official photo URL, "wiki": Wikipedia article title}
try:
    with open(os.path.join(app.root_path, "data", "university_images.json"), encoding="utf-8") as f:
        IMAGE_SOURCES = json.load(f)
except (OSError, ValueError):
    IMAGE_SOURCES = {}

def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def cover_for(name, url=None, country=None):
    """Cover for a card, best source first:
    1. your own photo/logo in static/img/universities/<name-slug>.<ext>
    2. an official-website photo URL in data/university_images.json ("image")
    3. a Wikipedia lead photo and then a live preview of the official site (both loaded by static/app.js)
    4. the country flag with the institution's initials."""
    slug = slugify(name)
    without_parens = slugify(re.sub(r"\([^)]*\)", "", name))
    paren_slugs = [slugify(m) for m in re.findall(r"\(([^)]+)\)", name) if slugify(m)]
    candidate_slugs = list(dict.fromkeys(s for s in [slug, without_parens, *paren_slugs] if s))

    src = IMAGE_SOURCES.get(name, {})
    cover = {"image": None, "is_logo": False, "official": src.get("image") or None, "wiki": src.get("wiki") or "",
             "site": url or "", "flag": flag_url(country, 320) if country else None,
             "flag_small": flag_url(country, 80) if country else None}
    allowed_exts = ("svg", "jpg", "jpeg", "png", "webp", "avif")
    for cand in candidate_slugs:
        for ext in allowed_exts:
            rel = f"static/img/universities/{cand}.{ext}"
            if os.path.exists(os.path.join(app.root_path, rel)):
                cover["image"] = "/" + rel
                cover["is_logo"] = True
                break
        if cover["image"] is not None:
            break
    if cover["image"] is None:
        uni_dir = os.path.join(app.root_path, "static", "img", "universities")
        if os.path.isdir(uni_dir):
            cand_set = set(candidate_slugs)
            for fname in sorted(os.listdir(uni_dir)):
                stem, ext = os.path.splitext(fname)
                if ext.lstrip(".").lower() in allowed_exts and slugify(stem) in cand_set:
                    cover["image"] = f"/static/img/universities/{fname}"
                    cover["is_logo"] = True
                    break
    words = [w for w in re.split(r"\W+", name) if w[:1].isupper() or w.isupper()]
    cover["initials"] = "".join(w[0] for w in words[:3]).upper() or name[:2].upper()
    cover["hue"] = zlib.crc32(name.encode()) % 360
    return cover


def days_left(deadline):
    """Whole days until the deadline, or None if there is none."""
    if not deadline:
        return None
    return (date.fromisoformat(deadline) - date.today()).days


def describe(text):
    """Hide the 'SAMPLE DATA' note in the CSV text and tell the template about it."""
    text = text or ""
    is_sample = "SAMPLE DATA" in text or "PLACEHOLDER" in text
    text = re.sub(r"\s*(SAMPLE DATA|PLACEHOLDER)\b.*$", "", text).strip()
    return text, is_sample


@app.context_processor
def inject_globals():
    return {"today": date.today().isoformat(), "data_updated": DATA_LAST_UPDATED,
            "cover_for": cover_for, "days_left": days_left, "describe": describe,
            "flag_url": flag_url, "flags": {c: flag_url(c, 80) for c in ISO}}


def counted(column, where=""):
    """[(value, how many listings)] for filter lists and the home page."""
    conn = get_db()
    rows = conn.execute(
        f"SELECT {column} AS v, COUNT(*) AS n FROM opportunities {where} "
        f"GROUP BY {column} ORDER BY n DESC, v").fetchall()
    conn.close()
    return [(r["v"], r["n"]) for r in rows]


# ---------- Home, Search, Detail ----------

@app.route("/")
def home():
    conn = get_db()
    closing = conn.execute(
        "SELECT * FROM opportunities WHERE deadline >= ? ORDER BY deadline LIMIT 5",
        (date.today().isoformat(),)).fetchall()
    total = conn.execute("SELECT COUNT(*) FROM opportunities").fetchone()[0]
    conn.close()
    type_counts = dict(counted("type"))
    return render_template(
        "index.html", total=total, type_counts=type_counts, closing=closing,
        subjects=counted("subject"), countries=counted("country"), counts_by_country=country_counts())


@app.route("/search")
def search():
    q = request.args.get("q", "").strip()
    opp_type = request.args.get("type", "")
    degree = request.args.get("degree", "")
    country = request.args.get("country", "")
    subject = request.args.get("subject", "")
    funding = request.args.get("funding", "")
    open_only = request.args.get("open_only", "")
    sort = request.args.get("sort", "deadline")
    page = max(1, request.args.get("page", 1, type=int))

    where, params = [], []
    if q:
        aliases = {
            "mit": ["Massachusetts Institute of Technology"], "caltech": ["California Institute of Technology"],
            "eth": ["ETH Zurich", "Swiss Federal Institute of Technology"], "ntu": ["Nanyang Technological University"],
            "nus": ["National University of Singapore"], "ucla": ["University of California, Los Angeles"],
            "ucb": ["University of California, Berkeley"], "usc": ["University of Southern California"],
            "nyu": ["New York University"], "ucl": ["University College London"], "kcl": ["King's College London"],
            "lse": ["London School of Economics"], "oxford": ["University of Oxford"],
            "cambridge": ["University of Cambridge"], "imperial": ["Imperial College London"],
            "tud": ["Delft University of Technology"], "tum": ["Technical University of Munich"],
            "anu": ["Australian National University"], "unsw": ["University of New South Wales"],
            "iit": ["Indian Institute of Technology"], "iisc": ["Indian Institute of Science"],
            "uoft": ["University of Toronto"],
        }
        terms = [q, *aliases.get(q.casefold(), [])]
        clauses = []
        for term in terms:
            clauses.append("(title LIKE ? OR institution LIKE ? OR subject LIKE ? OR country LIKE ?)")
            params.extend([f"%{term}%"] * 4)
        where.append("(" + " OR ".join(clauses) + ")")
    if opp_type:
        where.append("type = ?"); params.append(opp_type)
    if degree:
        where.append("(degree_level = ? OR degree_level = 'Any')"); params.append(degree)
    if country:
        where.append("country = ?"); params.append(country)
    if subject:
        where.append("subject = ?"); params.append(subject)
    if funding:
        where.append("funding_type = ?"); params.append(funding)
    if open_only:
        where.append("(deadline IS NULL OR deadline >= ?)"); params.append(date.today().isoformat())
    where_sql = " WHERE " + " AND ".join(where) if where else ""

    order_options = {"deadline": "deadline IS NULL, deadline ASC",
                     "title": "title ASC", "newest": "id DESC"}
    order_sql = order_options.get(sort, order_options["deadline"])

    conn = get_db()
    total = conn.execute("SELECT COUNT(*) FROM opportunities" + where_sql, params).fetchone()[0]
    total_pages = max(1, -(-total // PER_PAGE))
    page = min(page, total_pages)
    results = conn.execute(
        "SELECT * FROM opportunities" + where_sql + f" ORDER BY {order_sql} LIMIT ? OFFSET ?",
        params + [PER_PAGE, (page - 1) * PER_PAGE]).fetchall()
    conn.close()

    args = request.args.to_dict()
    args.pop("page", None)
    tab_args = {k: v for k, v in args.items() if k != "type"}

    return render_template(
        "results.html", results=results, total=total, page=page, total_pages=total_pages,
        args=args, tab_args=tab_args, type_counts=dict(counted("type")),
        countries=counted("country"), subjects=counted("subject"),
        fundings=dict(counted("funding_type")))


@app.route("/map")
def study_map():
    return render_template("map.html", counts=country_counts(), home_country="", target="")


@app.route("/opportunity/<int:opp_id>")
def detail(opp_id):
    conn = get_db()
    opp = conn.execute("SELECT * FROM opportunities WHERE id = ?", (opp_id,)).fetchone()
    conn.close()
    if opp is None:
        abort(404)
    return render_template("detail.html", opp=opp)




if __name__ == "__main__":
    app.run(debug=True)

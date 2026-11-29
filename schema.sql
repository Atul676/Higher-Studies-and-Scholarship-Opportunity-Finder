-- Opportunity catalogue used by search, details, and destination views.
DROP TABLE IF EXISTS application_documents;
DROP TABLE IF EXISTS applications;
DROP TABLE IF EXISTS documents;
DROP TABLE IF EXISTS student_profiles;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS opportunities;

CREATE TABLE opportunities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL CHECK (type IN ('programme','scholarship','research')),
    title TEXT NOT NULL,
    institution TEXT NOT NULL,
    country TEXT NOT NULL,
    degree_level TEXT NOT NULL CHECK (degree_level IN ('Masters','PhD','Any')),
    subject TEXT NOT NULL,
    description TEXT,
    funding_type TEXT NOT NULL DEFAULT 'None'
        CHECK (funding_type IN ('Full','Partial','Tuition waiver','Stipend','None')),
    funding_amount REAL,
    min_gpa_percent REAL,
    min_english REAL,
    eligible_countries TEXT,
    deadline TEXT,
    official_url TEXT NOT NULL
);

CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE student_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    current_degree TEXT,
    field_of_study TEXT,
    gpa_percent REAL,
    english_score REAL,
    citizenship TEXT,
    target_country TEXT
);

CREATE TABLE applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    opportunity_id INTEGER NOT NULL REFERENCES opportunities(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'Interested',
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, opportunity_id)
);

CREATE TABLE documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    doc_type TEXT NOT NULL,
    original_name TEXT NOT NULL,
    stored_name TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE application_documents (
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    PRIMARY KEY (application_id, document_id)
);

-- Shared database schema. Change it only after agreeing with the whole team.

DROP TABLE IF EXISTS application_documents;
DROP TABLE IF EXISTS documents;
DROP TABLE IF EXISTS applications;
DROP TABLE IF EXISTS student_profiles;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS opportunities;

-- Filled from data/opportunities.csv (read-only for the website)
CREATE TABLE opportunities (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    type             TEXT NOT NULL CHECK (type IN ('programme','scholarship','research')),
    title            TEXT NOT NULL,
    institution      TEXT NOT NULL,
    country          TEXT NOT NULL,
    degree_level     TEXT NOT NULL CHECK (degree_level IN ('Masters','PhD','Any')),
    subject          TEXT NOT NULL,
    description      TEXT,
    funding_type     TEXT NOT NULL DEFAULT 'None'
                     CHECK (funding_type IN ('Full','Partial','Tuition waiver','Stipend','None')),
    funding_amount   REAL,
    min_gpa_percent  REAL,
    min_english      REAL,
    eligible_countries TEXT,          -- comma list, empty = everyone
    deadline         TEXT,            -- YYYY-MM-DD
    official_url     TEXT NOT NULL
);

-- Student accounts and profiles
CREATE TABLE users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name     TEXT NOT NULL
);

CREATE TABLE student_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id),
    current_degree TEXT,
    undergraduate_program TEXT,
    intended_degree TEXT,
    field_of_study TEXT,
    gpa_percent REAL,
    english_score REAL,
    citizenship TEXT,
    target_country TEXT
);
-- Saved applications and uploaded documents
CREATE TABLE applications (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL REFERENCES users(id),
    opportunity_id INTEGER NOT NULL REFERENCES opportunities(id),
    status         TEXT NOT NULL DEFAULT 'Interested'
                   CHECK (status IN ('Interested','Preparing','Submitted','Accepted','Rejected')),
    notes          TEXT,
    UNIQUE (user_id, opportunity_id)
);

CREATE TABLE documents (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL REFERENCES users(id),
    doc_type      TEXT NOT NULL,      -- resume, transcript, recommendation, sop
    original_name TEXT NOT NULL,
    stored_name   TEXT NOT NULL UNIQUE
);

CREATE TABLE application_documents (
    application_id INTEGER NOT NULL REFERENCES applications(id),
    document_id    INTEGER NOT NULL REFERENCES documents(id),
    PRIMARY KEY (application_id, document_id)
);

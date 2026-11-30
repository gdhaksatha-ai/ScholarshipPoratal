PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    mobile        TEXT,                        -- 10-digit Indian mobile, unique when set
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'student' CHECK (role IN ('student', 'admin')),
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS profiles (
    user_id        INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    age            INTEGER,
    gender         TEXT,
    category       TEXT,
    annual_income  REAL,
    percentage     REAL,
    course         TEXT,
    current_year   TEXT,
    institution    TEXT,
    state          TEXT,
    is_disabled    INTEGER NOT NULL DEFAULT 0,
    disability_percent REAL,
    updated_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS scholarships (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    title            TEXT NOT NULL,
    provider         TEXT NOT NULL,
    description      TEXT,
    scheme_category  TEXT NOT NULL DEFAULT '', -- e.g. Merit, Girl student, SC/ST, Disability
    official_url     TEXT NOT NULL DEFAULT '',
    amount           REAL NOT NULL DEFAULT 0,
    start_date       TEXT,                     -- ISO date, NULL = already open
    deadline         TEXT NOT NULL,            -- ISO date YYYY-MM-DD (application end date)
    min_percentage   REAL,                     -- NULL = no limit
    max_income       REAL,
    max_age          INTEGER,
    categories       TEXT NOT NULL DEFAULT '', -- comma separated, empty = all
    genders          TEXT NOT NULL DEFAULT '',
    courses          TEXT NOT NULL DEFAULT '',
    eligible_years   TEXT NOT NULL DEFAULT '', -- e.g. 1st Year, 2nd Year (Lateral Entry)
    states           TEXT NOT NULL DEFAULT '', -- domicile requirement
    disability_only  INTEGER NOT NULL DEFAULT 0,
    min_disability_percent REAL,               -- e.g. 40 = needs 40% or above
    other_conditions TEXT NOT NULL DEFAULT '', -- conditions the portal cannot check; shown to the student
    required_docs    TEXT NOT NULL DEFAULT '', -- comma separated document names
    is_active        INTEGER NOT NULL DEFAULT 1,
    created_at       TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS applications (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    scholarship_id INTEGER NOT NULL REFERENCES scholarships(id) ON DELETE CASCADE,
    statement      TEXT,
    status         TEXT NOT NULL DEFAULT 'Submitted'
                   CHECK (status IN ('Submitted', 'Under Review', 'Approved', 'Rejected')),
    admin_remarks  TEXT,
    submitted_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reviewed_at    TEXT,
    UNIQUE (student_id, scholarship_id)
);

CREATE TABLE IF NOT EXISTS documents (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    label          TEXT NOT NULL,
    stored_name    TEXT NOT NULL,
    original_name  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_app_student ON applications(student_id);
CREATE INDEX IF NOT EXISTS idx_app_scholarship ON applications(scholarship_id);
CREATE INDEX IF NOT EXISTS idx_app_status ON applications(status);

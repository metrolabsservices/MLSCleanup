-- SQLite Schema for Metrolabs Employee Staging and Master Data

-- 1. Master Employee Table
CREATE TABLE IF NOT EXISTS employees_master (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    emp_code TEXT UNIQUE,
    uan TEXT UNIQUE,
    pf_member_id TEXT,
    full_name TEXT NOT NULL,
    normalized_name TEXT,
    gender TEXT,
    dob TEXT,
    doj TEXT,
    doe TEXT,
    status TEXT DEFAULT 'ACTIVE', -- ACTIVE, EXITED, ON_LEAVE
    pan TEXT,
    aadhaar TEXT,
    father_or_spouse_name TEXT,
    marital_status TEXT,
    mobile TEXT,
    email TEXT,
    official_email TEXT,
    current_address TEXT,
    permanent_address TEXT,
    bank_account_no TEXT,
    bank_name TEXT,
    bank_ifsc TEXT,
    department TEXT,
    designation TEXT,
    gross_salary REAL,
    source_notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Source Tracking / Ingestion Audit Log
CREATE TABLE IF NOT EXISTS ingestion_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_name TEXT NOT NULL,
    file_type TEXT,
    rows_imported INTEGER,
    imported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3. Staging Raw Table (stores all rows parsed from raw sheets for reference)
CREATE TABLE IF NOT EXISTS staging_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_file TEXT,
    raw_emp_code TEXT,
    raw_uan TEXT,
    raw_name TEXT,
    raw_pan TEXT,
    raw_data_json TEXT,
    matched_master_id INTEGER,
    imported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(matched_master_id) REFERENCES employees_master(id)
);

-- Indexes for lightning fast gap querying & reconciliation
CREATE INDEX IF NOT EXISTS idx_emp_uan ON employees_master(uan);
CREATE INDEX IF NOT EXISTS idx_emp_pan ON employees_master(pan);
CREATE INDEX IF NOT EXISTS idx_emp_code ON employees_master(emp_code);
CREATE INDEX IF NOT EXISTS idx_emp_status ON employees_master(status);

import sqlite3

db_path = r'e:\Metrolabs\repos\MLSCleanup\database\mls_employees.db'
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

print("Renaming tables in SQLite...")

# Check if raw_employees exists, rename to raw_master_employees
cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='raw_employees';")
if cursor.fetchone():
    cursor.execute("DROP TABLE IF EXISTS raw_master_employees;")
    cursor.execute("ALTER TABLE raw_employees RENAME TO raw_master_employees;")
    print("Renamed 'raw_employees' -> 'raw_master_employees'")
else:
    print("'raw_employees' not found or already renamed.")

# Check if raw_interns exists, rename to raw_master_interns
cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='raw_interns';")
if cursor.fetchone():
    cursor.execute("DROP TABLE IF EXISTS raw_master_interns;")
    cursor.execute("ALTER TABLE raw_interns RENAME TO raw_master_interns;")
    print("Renamed 'raw_interns' -> 'raw_master_interns'")
else:
    print("'raw_interns' not found or already renamed.")

# Recreate all views pointing to raw_master_employees
print("Recreating SQL Views pointing to raw_master_employees...")

cursor.execute("DROP VIEW IF EXISTS view_valid_employees;")
cursor.execute("""
CREATE VIEW view_valid_employees AS
SELECT
    excel_row_num,
    NULLIF(TRIM("Employee. ID"), '') AS emp_id,
    TRIM("Name") AS emp_name,
    UPPER(TRIM("Name")) AS norm_name,
    NULLIF(TRIM("GENDER"), '') AS gender,
    NULLIF(TRIM("Date of Birth"), '') AS dob,
    NULLIF(TRIM("DATE OF JOINING (PF)"), '') AS pf_doj,
    NULLIF(TRIM("Actual DOJ"), '') AS actual_doj,
    NULLIF(TRIM("LWD/ Date of Exit"), '') AS exit_date,
    NULLIF(TRIM("Contact Number"), '') AS mobile,
    NULLIF(TRIM("Email"), '') AS email,
    NULLIF(UPPER(TRIM("Pan Card")), '') AS pan,
    NULLIF(REPLACE(TRIM("Aadhar Number"), ' ', ''), '') AS aadhaar,
    NULLIF(TRIM("UAN.NO"), '') AS uan,
    NULLIF(TRIM("ESIC.NO"), '') AS esic,
    NULLIF(TRIM("Designation"), '') AS designation,
    NULLIF(TRIM("Permanent Address"), '') AS permanent_address,
    NULLIF(TRIM("Temporary Address"), '') AS temporary_address,
    NULLIF(TRIM("Bank Account Number"), '') AS bank_account,
    NULLIF(TRIM("IFSC Code"), '') AS bank_ifsc,
    NULLIF(TRIM("Bank Name"), '') AS bank_name,
    NULLIF(TRIM("Father Name"), '') AS father_name
FROM raw_master_employees
WHERE TRIM("Name") != '' 
  AND LOWER(TRIM("Name")) NOT IN ('nan', 'none', 'null');
""")

# Recreate view_missing_address
cursor.execute("DROP VIEW IF EXISTS view_missing_address;")
cursor.execute("""
CREATE VIEW view_missing_address AS
SELECT
    excel_row_num,
    emp_id,
    emp_name,
    mobile,
    pan,
    aadhaar,
    pf_doj,
    designation,
    permanent_address,
    temporary_address
FROM view_valid_employees
WHERE (permanent_address IS NULL OR LOWER(permanent_address) IN ('not provided', 'na', 'n/a', '-', 'nil'))
  AND (temporary_address IS NULL OR LOWER(temporary_address) IN ('not provided', 'na', 'n/a', '-', 'nil'));
""")

# Recreate view_missing_pan
cursor.execute("DROP VIEW IF EXISTS view_missing_pan;")
cursor.execute("""
CREATE VIEW view_missing_pan AS
SELECT
    excel_row_num,
    emp_id,
    emp_name,
    mobile,
    aadhaar,
    pf_doj,
    designation,
    permanent_address
FROM view_valid_employees
WHERE pan IS NULL OR LENGTH(pan) < 10 OR pan = '0' OR pan LIKE 'NILL%';
""")

# Recreate view_missing_pan_and_address
cursor.execute("DROP VIEW IF EXISTS view_missing_pan_and_address;")
cursor.execute("""
CREATE VIEW view_missing_pan_and_address AS
SELECT
    v.excel_row_num,
    v.emp_id,
    v.emp_name,
    v.mobile,
    v.aadhaar,
    v.pf_doj,
    v.designation
FROM view_valid_employees v
WHERE (v.pan IS NULL OR LENGTH(v.pan) < 10 OR v.pan = '0' OR v.pan LIKE 'NILL%')
  AND ((v.permanent_address IS NULL OR LOWER(v.permanent_address) IN ('not provided', 'na', 'n/a', '-', 'nil'))
       AND (v.temporary_address IS NULL OR LOWER(v.temporary_address) IN ('not provided', 'na', 'n/a', '-', 'nil')));
""")

# Recreate view_missing_bank
cursor.execute("DROP VIEW IF EXISTS view_missing_bank;")
cursor.execute("""
CREATE VIEW view_missing_bank AS
SELECT
    excel_row_num,
    emp_id,
    emp_name,
    mobile,
    pan,
    bank_account,
    bank_ifsc,
    bank_name
FROM view_valid_employees
WHERE bank_account IS NULL 
   OR bank_ifsc IS NULL 
   OR bank_account = '0'
   OR bank_ifsc = '0'
   OR LOWER(bank_account) IN ('na', 'n/a', '-');
""")

# Recreate view_missing_uan
cursor.execute("DROP VIEW IF EXISTS view_missing_uan;")
cursor.execute("""
CREATE VIEW view_missing_uan AS
SELECT
    excel_row_num,
    emp_id,
    emp_name,
    mobile,
    pan,
    pf_doj,
    uan
FROM view_valid_employees
WHERE uan IS NULL 
   OR uan = '0'
   OR LOWER(uan) IN ('na', 'n/a', '-', 'new employee')
   OR LENGTH(uan) < 12;
""")

# Recreate view_duplicate_names
cursor.execute("DROP VIEW IF EXISTS view_duplicate_names;")
cursor.execute("""
CREATE VIEW view_duplicate_names AS
SELECT
    norm_name,
    COUNT(*) AS occurrence_count,
    GROUP_CONCAT(excel_row_num, ', ') AS excel_rows,
    GROUP_CONCAT(COALESCE(emp_id, 'NO_ID'), ', ') AS emp_ids,
    GROUP_CONCAT(COALESCE(pan, 'NO_PAN'), ', ') AS pans,
    GROUP_CONCAT(COALESCE(pf_doj, 'NO_DOJ'), ', ') AS dojs,
    GROUP_CONCAT(COALESCE(designation, 'NO_DESIG'), ' | ') AS designations
FROM view_valid_employees
GROUP BY norm_name
HAVING COUNT(*) > 1
ORDER BY occurrence_count DESC, norm_name ASC;
""")

# Recreate view_kpi_metrics
cursor.execute("DROP VIEW IF EXISTS view_kpi_metrics;")
cursor.execute("""
CREATE VIEW view_kpi_metrics AS
SELECT
    (SELECT COUNT(*) FROM raw_master_employees) AS total_raw_rows,
    (SELECT COUNT(*) FROM view_valid_employees) AS total_valid_employees,
    (SELECT COUNT(DISTINCT norm_name) FROM view_valid_employees) AS unique_names_count,
    (SELECT COUNT(DISTINCT pan) FROM view_valid_employees WHERE pan IS NOT NULL) AS unique_pans_count,
    (SELECT COUNT(DISTINCT aadhaar) FROM view_valid_employees WHERE aadhaar IS NOT NULL) AS unique_aadhaars_count,
    (SELECT COUNT(*) FROM view_missing_address) AS missing_address_count,
    (SELECT COUNT(*) FROM view_missing_pan) AS missing_pan_count,
    (SELECT COUNT(*) FROM view_missing_pan_and_address) AS missing_both_pan_address_count,
    (SELECT COUNT(*) FROM view_missing_bank) AS missing_bank_count,
    (SELECT COUNT(*) FROM view_missing_uan) AS missing_uan_count,
    (SELECT COUNT(*) FROM view_duplicate_names) AS distinct_duplicate_names_count,
    (SELECT SUM(occurrence_count) FROM view_duplicate_names) AS total_duplicate_rows_count,
    (SELECT COUNT(*) FROM raw_master_interns) AS total_intern_rows;
""")

conn.commit()

# Verify
cursor.execute("SELECT total_raw_rows, total_valid_employees, total_intern_rows FROM view_kpi_metrics;")
print("Verification of views with raw_master_employees:", cursor.fetchone())

conn.close()
print("Tables renamed and views updated successfully!")

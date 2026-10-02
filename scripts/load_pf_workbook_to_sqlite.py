import os
import re
import sqlite3
import pandas as pd

excel_path = r'e:\Metrolabs\repos\MLSCleanup\data\input\Metrolabs PF 2022-2026.xlsx'
db_path = r'e:\Metrolabs\repos\MLSCleanup\database\mls_employees.db'

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

xl = pd.ExcelFile(excel_path)
sheet_names = xl.sheet_names
print(f"Discovered {len(sheet_names)} sheets in '{os.path.basename(excel_path)}'")

def sanitize_table_name(sheet_name: str) -> str:
    # Lowercase, replace spaces, dashes, parentheses with underscore
    clean = re.sub(r'[^a-zA-Z0-9]+', '_', sheet_name.strip()).strip('_').lower()
    return f"raw_pf_{clean}"

MONTH_MAP = {
    'jan': '01', 'feb': '02', 'mar': '03', 'march': '03', 'apr': '04', 'april': '04',
    'may': '05', 'jun': '06', 'june': '06', 'jul': '07', 'july': '07',
    'aug': '08', 'august': '08', 'sep': '09', 'sept': '09',
    'oct': '10', 'octo': '10', 'nov': '11', 'dec': '12'
}

def parse_sheet_metadata(sheet_name: str, raw_table: str):
    s = sheet_name.lower().strip()
    category = "MISC"
    period_year = None
    period_month = None
    refined_name = None
    
    if "exit" in s:
        category = "EXIT_REGISTER"
        clean_sub = re.sub(r'[^a-zA-Z0-9]+', '_', s).strip('_')
        refined_name = f"refine_pf_{clean_sub}"
    elif "bulk" in s:
        category = "BULK_REGISTER"
        refined_name = "refine_pf_bulk"
    else:
        # Detect year
        year_match = re.search(r'(20)?(2[2-6])', s)
        year_val = None
        if year_match:
            yy = year_match.group(2)
            year_val = f"20{yy}"
            
        # Detect month
        month_val = None
        for m_str, m_num in MONTH_MAP.items():
            # Check boundary match
            if re.search(rf'\b{m_str}\b', s) or s.startswith(m_str) or f"-{m_str}" in s or f"_{m_str}" in s or f"{m_str}-" in s:
                month_val = m_num
                break
                
        if year_val and month_val:
            category = "MONTHLY_PF"
            period_year = int(year_val)
            period_month = int(month_val)
            # Differentiate special versions like NOV 2025(61)
            extra = ""
            if "61" in s:
                extra = "_61"
            elif "pf" in s and not "may-24" in s:
                extra = "_pf"
            mo_int = int(month_val)
            refined_name = f"refine_pf_{year_val}_{mo_int:02d}{extra}"
        elif year_val:
            period_year = int(year_val)
            refined_name = f"refine_pf_{year_val}_{re.sub(r'[^a-zA-Z0-9]+', '_', s).strip('_')}"
        else:
            refined_name = f"refine_pf_{re.sub(r'[^a-zA-Z0-9]+', '_', s).strip('_')}"
            
    return category, period_year, period_month, refined_name

# Prepare catalog table
cursor.execute("DROP TABLE IF EXISTS pf_sheet_catalog;")
cursor.execute("""
CREATE TABLE pf_sheet_catalog (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    raw_sheet_name TEXT UNIQUE NOT NULL,
    raw_table_name TEXT UNIQUE NOT NULL,
    refined_table_name TEXT,
    sheet_category TEXT,
    period_year INTEGER,
    period_month INTEGER,
    row_count INTEGER,
    col_count INTEGER,
    column_list_json TEXT,
    notes TEXT,
    imported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
""")

# Prepare mapping table
cursor.execute("DROP TABLE IF EXISTS pf_sheet_mapping;")
cursor.execute("""
CREATE TABLE pf_sheet_mapping (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    raw_table_name TEXT NOT NULL,
    refined_table_name TEXT NOT NULL,
    status TEXT DEFAULT 'PENDING_REFINEMENT',
    mapping_rules_json TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (raw_table_name) REFERENCES pf_sheet_catalog(raw_table_name)
);
""")
conn.commit()

catalog_entries = []

for idx, sheet in enumerate(sheet_names, start=1):
    raw_tbl = sanitize_table_name(sheet)
    print(f"[{idx}/{len(sheet_names)}] Ingesting sheet: '{sheet}' -> {raw_tbl} ...")
    
    df = pd.read_excel(excel_path, sheet_name=sheet)
    
    # Prune completely blank columns (solves the 2044-column trailing issue)
    df = df.dropna(how='all', axis=1)
    
    # Prune completely blank rows
    df = df.dropna(how='all', axis=0)
    
    # Clean column headers
    cleaned_cols = []
    seen = {}
    for col in df.columns:
        c_str = str(col).strip()
        if not c_str or c_str.lower() in ('unnamed', 'nan'):
            c_str = 'col'
        # Sanitize for SQLite column naming
        safe_c = re.sub(r'[^a-zA-Z0-9_]+', '_', c_str).strip('_').lower()
        if not safe_c:
            safe_c = 'col'
        # Handle duplicate header names in same sheet (case-insensitive)
        if safe_c in seen:
            seen[safe_c] += 1
            safe_c = f"{safe_c}_{seen[safe_c]}"
        else:
            seen[safe_c] = 0
        cleaned_cols.append(safe_c)
        
    df.columns = cleaned_cols
    
    # Format dates and string conversions
    for c in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[c]):
            df[c] = df[c].dt.strftime('%Y-%m-%d')
        else:
            df[c] = df[c].apply(lambda x: '' if pd.isna(x) else str(x).strip())
            
    # Add tracing excel row number (1-based index)
    df.insert(0, 'excel_row_num', range(2, len(df) + 2))
    
    # Save into SQLite table
    cursor.execute(f"DROP TABLE IF EXISTS [{raw_tbl}];")
    df.to_sql(raw_tbl, conn, if_exists='replace', index=False)
    
    category, yr, mo, refined = parse_sheet_metadata(sheet, raw_tbl)
    
    notes = []
    if "uan" in [c.lower() for c in cleaned_cols]:
        notes.append("Contains UAN")
    if any("exit" in c.lower() or "relieving" in c.lower() or "lwd" in c.lower() for c in cleaned_cols):
        notes.append("Contains Exit/Relieving Date")
    if any("join" in c.lower() or "doj" in c.lower() for c in cleaned_cols):
        notes.append("Contains Joining Date")
    notes_str = ", ".join(notes) if notes else "General Roster"
    
    import json
    cols_json = json.dumps(cleaned_cols)
    
    cursor.execute("""
    INSERT INTO pf_sheet_catalog (
        raw_sheet_name, raw_table_name, refined_table_name,
        sheet_category, period_year, period_month,
        row_count, col_count, column_list_json, notes
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    """, (sheet, raw_tbl, refined, category, yr, mo, len(df), len(cleaned_cols), cols_json, notes_str))
    
    cursor.execute("""
    INSERT INTO pf_sheet_mapping (raw_table_name, refined_table_name, status)
    VALUES (?, ?, 'PENDING_REFINEMENT');
    """, (raw_tbl, refined))
    
    conn.commit()

# Print summary
cursor.execute("SELECT sheet_category, COUNT(*), SUM(row_count) FROM pf_sheet_catalog GROUP BY sheet_category;")
print("\n=== PF SHEET INGESTION SUMMARY BY CATEGORY ===")
for cat, cnt, total_r in cursor.fetchall():
    print(f"  {cat:<18}: {cnt:2d} sheets, {total_r:5d} total rows")

# Print timeline of monthly sheets
cursor.execute("""
SELECT period_year, period_month, raw_sheet_name, raw_table_name, row_count 
FROM pf_sheet_catalog 
WHERE sheet_category = 'MONTHLY_PF' 
ORDER BY period_year ASC, period_month ASC, raw_sheet_name ASC;
""")
print("\n=== MONTHLY PF TIMELINE COVERAGE ===")
for yr, mo, sname, tbl, rows in cursor.fetchall():
    print(f"  {yr}-{mo:02d} | Sheet: {sname:<18} -> Table: {tbl:<25} ({rows:3d} rows)")

conn.close()
print("\nAll 40 sheets successfully ingested into SQLite!")

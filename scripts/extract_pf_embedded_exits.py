"""
scripts/extract_pf_embedded_exits.py
===================================
Metrolabs Employee Data Cleanup Engine: Stage 2 Extension
Extracts all embedded exit sub-tables across all monthly PF sheets
into a single combined master table: refine_pf_embedded_exits.
Preserves 100% auditability and raw Excel row traceability.
"""

import sqlite3
import re
import json
import openpyxl
import pandas as pd
from datetime import datetime

EXCEL_PATH = 'data/input/Metrolabs PF 2022-2026.xlsx'
DB_PATH = 'database/mls_employees.db'

def clean_str(val):
    if val is None or pd.isna(val):
        return None
    s = str(val).strip()
    if not s or s.lower() in ['none', 'nan', 'null', '-', 'n/a', 'na', 'not provided', 'nil', '#n/a']:
        return None
    return s

def clean_name(val):
    s = clean_str(val)
    if not s:
        return None, None
    s = re.sub(r'\s+', ' ', s)
    title_name = s.title()
    norm = re.sub(r'[^A-Za-z0-9 ]', '', s.upper())
    norm = re.sub(r'\s+', ' ', norm).strip()
    return title_name, norm

def clean_uan(val):
    s = clean_str(val)
    if not s:
        return None
    if s.endswith('.0'):
        s = s[:-2]
    digits = ''.join(c for c in s if c.isdigit())
    if len(digits) == 12:
        return digits
    if 0 < len(digits) < 12:
        return digits.zfill(12)
    return None

def clean_date(val):
    s = clean_str(val)
    if not s:
        return None
    # Fix typo '2812-2022' -> '2022-12-28'
    if s == '2812-2022':
        return '2022-12-28'
    # Try parsing text dates like '24th June 2025' or 'JAN 2ND 2025'
    s_cleaned = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', s, flags=re.IGNORECASE)
    is_iso = bool(re.match(r'^\d{4}-\d{2}-\d{2}', s_cleaned))
    try:
        dt = pd.to_datetime(s_cleaned, errors='coerce', dayfirst=not is_iso)
        if pd.isna(dt):
            dt = pd.to_datetime(s_cleaned, errors='coerce', dayfirst=is_iso)
        if not pd.isna(dt):
            return dt.strftime('%Y-%m-%d')
    except Exception:
        pass
    return None

def extract_embedded_exits():
    print("=" * 65)
    print("  EXTRACTING EMBEDDED PF EXIT SUB-TABLES INTO MASTER TABLE")
    print("=" * 65)

    wb = openpyxl.load_workbook(EXCEL_PATH, data_only=True)
    records = []

    for sname in wb.sheetnames:
        ws = wb[sname]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue

        # Look for subtable header in the lower section of the sheet
        sub_header_idx = None
        sub_header_cols = None

        for r_idx, row in enumerate(rows):
            non_empty = [c for c in row if c is not None and str(c).strip() != '']
            row_str = ' '.join([str(c).strip().lower() for c in non_empty])
            # Must contain relieving or exit date and name or employee, starting after row 12
            if r_idx >= 12 and ('relieving' in row_str or 'exit date' in row_str) and ('name' in row_str or 'employee' in row_str):
                sub_header_idx = r_idx
                sub_header_cols = [str(c).strip() for c in non_empty]
                break

        if sub_header_idx is None:
            continue

        print(f"Sheet '{sname}': Found sub-table header at Row {sub_header_idx + 1}: {sub_header_cols}")

        # Determine column indexes by checking header names
        header_lower = [c.lower() for c in sub_header_cols]
        name_idx, doj_idx, uan_idx, exit_idx = 0, 1, 2, 3

        for i, h in enumerate(header_lower):
            if 'uan' in h:
                uan_idx = i
            elif 'relieving' in h or 'exit' in h:
                exit_idx = i
            elif 'join' in h or 'from' in h:
                doj_idx = i
            elif 'name' in h and 'employee' in h:
                name_idx = i

        # Parse data rows below sub-header
        for r_idx in range(sub_header_idx + 1, len(rows)):
            row = rows[r_idx]
            non_empty = [c for c in row if c is not None and str(c).strip() != '']
            if not non_empty:
                continue

            first_val = str(non_empty[0]).strip().lower()
            if 'total' in first_val or 'grand' in first_val:
                break
            if any(kw in first_val for kw in ['employee name', 'name of the employee', 'uan.no']):
                break

            # Raw row cells backup
            raw_cells = [str(c).strip() for c in non_empty if c is not None and str(c).strip() != '']

            # Extract fields
            name_raw = None
            doj_raw = None
            uan_raw = None
            exit_raw = None
            notes = None

            # Check if this row is a note/instruction (e.g. 'remove pf exit date')
            joined_row = ' '.join(raw_cells).lower()
            if 'remove pf exit date' in joined_row:
                notes = 'remove pf exit date'

            # Try by positional header index if within bounds
            if len(non_empty) > name_idx:
                name_raw = non_empty[name_idx]

            # Also check heuristic matching across non-empty cells
            for cell in non_empty:
                c_str = str(cell).strip()
                if not c_str:
                    continue
                # 12-digit UAN
                digits = re.sub(r'\D', '', c_str)
                if len(digits) == 12 and uan_raw is None:
                    uan_raw = digits
                    continue

                # Date candidate
                d_clean = clean_date(c_str)
                if d_clean:
                    if doj_raw is None:
                        doj_raw = d_clean
                    elif exit_raw is None:
                        exit_raw = d_clean
                    continue

                # Name candidate if name_raw not valid
                if name_raw is None and not any(ch.isdigit() for ch in c_str) and len(c_str) > 2:
                    if c_str.lower() not in ['remove pf exit date', '#n/a', 'na', '-']:
                        name_raw = c_str

            emp_name, norm_name = clean_name(name_raw)

            # Filter out any ghost header strings
            if not emp_name or norm_name in ['NAME OF THE EMPLOYEE', 'EMPLOYEE NAME', 'NAME']:
                continue

            uan = clean_uan(uan_raw)
            doj = doj_raw if doj_raw else clean_date(non_empty[doj_idx] if len(non_empty) > doj_idx else None)
            exit_date = exit_raw if exit_raw else clean_date(non_empty[exit_idx] if len(non_empty) > exit_idx else None)

            # If doj is later than exit_date, swap them
            if doj and exit_date and doj > exit_date:
                doj, exit_date = exit_date, doj

            rec = {
                'emp_name': emp_name,
                'norm_name': norm_name,
                'uan': uan,
                'doj': doj,
                'exit_date': exit_date,
                'source_sheet_name': sname,
                'raw_excel_row_num': r_idx + 1,
                'raw_cells_json': json.dumps(raw_cells),
                'notes': notes
            }
            records.append(rec)

    print(f"\nTotal extracted embedded exit records: {len(records)}")

    # Write to SQLite table refine_pf_embedded_exits
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("DROP TABLE IF EXISTS refine_pf_embedded_exits")
    cursor.execute("""
        CREATE TABLE refine_pf_embedded_exits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            emp_name TEXT NOT NULL,
            norm_name TEXT NOT NULL,
            uan TEXT,
            doj DATE,
            exit_date DATE,
            source_sheet_name TEXT NOT NULL,
            raw_excel_row_num INTEGER NOT NULL,
            raw_cells_json TEXT,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    for r in records:
        cursor.execute("""
            INSERT INTO refine_pf_embedded_exits (
                emp_name, norm_name, uan, doj, exit_date, source_sheet_name, raw_excel_row_num, raw_cells_json, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            r['emp_name'], r['norm_name'], r['uan'], r['doj'], r['exit_date'],
            r['source_sheet_name'], r['raw_excel_row_num'], r['raw_cells_json'], r['notes']
        ))

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_embed_exit_norm_name ON refine_pf_embedded_exits(norm_name);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_embed_exit_uan ON refine_pf_embedded_exits(uan);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_embed_exit_sheet ON refine_pf_embedded_exits(source_sheet_name);")

    conn.commit()

    # Verify table contents
    cursor.execute("SELECT count(1), count(distinct norm_name), count(exit_date) FROM refine_pf_embedded_exits")
    cnt, uniq_names, exit_cnt = cursor.fetchone()
    print(f"\n[SUCCESS] Table 'refine_pf_embedded_exits' created in {DB_PATH}:")
    print(f"  - Total Rows: {cnt}")
    print(f"  - Unique Individuals: {uniq_names}")
    print(f"  - Confirmed Relieving Dates: {exit_cnt}")

    # Now let's integrate these exits into refine_pf_unique_members
    print("\nIntegrating embedded exits into 'refine_pf_unique_members'...")
    cursor.execute("""
        SELECT norm_name, uan, exit_date, source_sheet_name 
        FROM refine_pf_embedded_exits 
        WHERE exit_date IS NOT NULL
    """)
    exit_rows = cursor.fetchall()
    updated_members = 0

    for norm, uan, exit_d, sheet in exit_rows:
        # Match by UAN or norm_name
        if uan:
            cursor.execute("""
                UPDATE refine_pf_unique_members
                SET confirmed_exit_date = COALESCE(confirmed_exit_date, ?)
                WHERE uan = ? OR norm_name = ?
            """, (exit_d, uan, norm))
        else:
            cursor.execute("""
                UPDATE refine_pf_unique_members
                SET confirmed_exit_date = COALESCE(confirmed_exit_date, ?)
                WHERE norm_name = ?
            """, (exit_d, norm))
        if cursor.rowcount > 0:
            updated_members += cursor.rowcount

    conn.commit()
    print(f"  - Enriched/Updated {updated_members} matching entries in 'refine_pf_unique_members'!")

    # Check updated status count
    cursor.execute("""
        SELECT 
            CASE WHEN confirmed_exit_date IS NOT NULL THEN 'EXITED' ELSE 'ACTIVE_IN_PF' END as derived_status,
            count(1) 
        FROM refine_pf_unique_members 
        GROUP BY derived_status
    """)
    print("  - Current unique member status breakdown:", cursor.fetchall())

    conn.close()
    print("=" * 65)

if __name__ == '__main__':
    extract_embedded_exits()

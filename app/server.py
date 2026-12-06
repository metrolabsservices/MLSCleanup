import os
import re
import sqlite3
from typing import Optional, List, Dict, Any
from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

app = FastAPI(title="Metrolabs Employee Data Cleanup Engine", version="1.0.0")

DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "docs", "mls_employees.db"))
STATIC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "docs"))

def get_db_connection():
    if not os.path.exists(DB_PATH):
        raise HTTPException(status_code=500, detail="Database file not found. Run load_excel_to_sqlite.py first.")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

# Static files mount
if not os.path.exists(STATIC_DIR):
    os.makedirs(STATIC_DIR, exist_ok=True)

@app.get("/")
def serve_index():
    index_file = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index_file):
        return FileResponse(index_file)
    return {"message": "Metrolabs Employee Staging API is running. UI index.html not yet placed in static directory."}

@app.get("/api/kpis")
def get_kpis():
    """Live metrics directly from the view_kpi_metrics SQLite view."""
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM view_kpi_metrics;")
        row = cur.fetchone()
        if not row:
            return {}
        return dict(row)
    finally:
        conn.close()

GAP_VIEWS = {
    "missing_address": "view_missing_address",
    "missing_pan": "view_missing_pan",
    "missing_both": "view_missing_pan_and_address",
    "missing_bank": "view_missing_bank",
    "missing_uan": "view_missing_uan"
}

@app.get("/api/gaps/{gap_key}")
def get_gap_data(
    gap_key: str,
    search: Optional[str] = None,
    limit: int = 100,
    offset: int = 0
):
    if gap_key not in GAP_VIEWS:
        raise HTTPException(status_code=400, detail=f"Invalid gap_key. Must be one of: {list(GAP_VIEWS.keys())}")
    
    view_name = GAP_VIEWS[gap_key]
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        where_clauses = []
        params = []
        
        if search and search.strip():
            term = f"%{search.strip()}%"
            where_clauses.append("(emp_name LIKE ? OR emp_id LIKE ? OR mobile LIKE ?)")
            params.extend([term, term, term])
            
        where_sql = (" WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
        
        # Count total
        count_sql = f"SELECT COUNT(*) FROM {view_name}{where_sql};"
        cur.execute(count_sql, params)
        total = cur.fetchone()[0]
        
        # Fetch page
        data_sql = f"SELECT * FROM {view_name}{where_sql} LIMIT ? OFFSET ?;"
        cur.execute(data_sql, params + [limit, offset])
        rows = [dict(r) for r in cur.fetchall()]
        
        return {
            "view": view_name,
            "total": total,
            "limit": limit,
            "offset": offset,
            "rows": rows
        }
    finally:
        conn.close()

@app.get("/api/duplicates")
def get_duplicates(search: Optional[str] = None, limit: int = 100, offset: int = 0):
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        params = []
        where_sql = ""
        if search and search.strip():
            where_sql = " WHERE norm_name LIKE ? "
            params.append(f"%{search.strip().upper()}%")
            
        cur.execute(f"SELECT COUNT(*) FROM view_duplicate_names{where_sql};", params)
        total = cur.fetchone()[0]
        
        cur.execute(f"SELECT * FROM view_duplicate_names{where_sql} LIMIT ? OFFSET ?;", params + [limit, offset])
        rows = [dict(r) for r in cur.fetchall()]
        return {"total": total, "rows": rows}
    finally:
        conn.close()

@app.get("/api/raw-employees")
def get_raw_employees(
    search: Optional[str] = None,
    limit: int = 50,
    offset: int = 0
):
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        params = []
        where_sql = ""
        if search and search.strip():
            term = f"%{search.strip()}%"
            where_sql = ' WHERE "Name" LIKE ? OR "Employee. ID" LIKE ? OR "Pan Card" LIKE ? OR "Contact Number" LIKE ? '
            params.extend([term, term, term, term])
            
        cur.execute(f'SELECT COUNT(*) FROM raw_master_employees{where_sql};', params)
        total = cur.fetchone()[0]
        
        # Get column names
        cur.execute('PRAGMA table_info(raw_master_employees);')
        columns = [r["name"] for r in cur.fetchall()]
        
        cur.execute(f'SELECT * FROM raw_master_employees{where_sql} LIMIT ? OFFSET ?;', params + [limit, offset])
        rows = [dict(r) for r in cur.fetchall()]
        
        return {
            "columns": columns,
            "total": total,
            "limit": limit,
            "offset": offset,
            "rows": rows
        }
    finally:
        conn.close()

@app.get("/api/raw-interns")
def get_raw_interns(
    search: Optional[str] = None,
    limit: int = 50,
    offset: int = 0
):
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        params = []
        where_sql = ""
        if search and search.strip():
            term = f"%{search.strip()}%"
            where_sql = ' WHERE "Name of the employee" LIKE ? OR "Emp Id" LIKE ? OR "Contact num1" LIKE ? '
            params.extend([term, term, term])
            
        cur.execute(f'SELECT COUNT(*) FROM raw_master_interns{where_sql};', params)
        total = cur.fetchone()[0]
        
        cur.execute('PRAGMA table_info(raw_master_interns);')
        columns = [r["name"] for r in cur.fetchall()]
        
        cur.execute(f'SELECT * FROM raw_master_interns{where_sql} LIMIT ? OFFSET ?;', params + [limit, offset])
        rows = [dict(r) for r in cur.fetchall()]
        
        return {
            "columns": columns,
            "total": total,
            "limit": limit,
            "offset": offset,
            "rows": rows
        }
    finally:
        conn.close()

@app.get("/api/db/tables")
def get_all_db_tables():
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT name, type, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type DESC, name ASC;")
        entries = cur.fetchall()
        
        tables_data = []
        for row in entries:
            name = row["name"]
            item_type = row["type"]
            
            # Category detection
            if name.startswith("raw_master_"):
                category = "Master Raw"
            elif name.startswith("raw_pf_"):
                category = "PF Raw"
            elif name.startswith("refine_pf_"):
                category = "Refined PF"
            elif name.startswith("refine_master_"):
                category = "Refined Master"
            elif name.startswith("refine_docs_") or name == "doc_file_catalog":
                category = "Employee Docs"
            elif name in ("pf_sheet_catalog", "pf_sheet_mapping", "ingestion_sources", "staging_records", "employees_master"):
                category = "Catalogs & Schemas"
            elif name.startswith("view_"):
                category = "Dynamic SQL Views"
            else:
                category = "Other"
                
            # Count columns
            cur.execute(f'PRAGMA table_info([{name}]);')
            cols_info = cur.fetchall()
            col_count = len(cols_info)
            
            # Count rows
            try:
                cur.execute(f'SELECT COUNT(*) FROM [{name}];')
                row_count = cur.fetchone()[0]
            except Exception:
                row_count = 0
                
            tables_data.append({
                "name": name,
                "type": item_type,
                "category": category,
                "row_count": row_count,
                "col_count": col_count
            })
            
        return {"total": len(tables_data), "tables": tables_data}
    finally:
        conn.close()

@app.get("/api/db/table/{table_name}/schema")
def get_table_schema(table_name: str):
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT name, type, sql FROM sqlite_master WHERE name = ?;", (table_name,))
        meta = cur.fetchone()
        if not meta:
            raise HTTPException(status_code=404, detail=f"Table or view '{table_name}' not found.")
            
        cur.execute(f'PRAGMA table_info([{table_name}]);')
        columns = [
            {
                "cid": r["cid"],
                "name": r["name"],
                "type": r["type"] or "TEXT",
                "notnull": bool(r["notnull"]),
                "dflt_value": r["dflt_value"],
                "pk": bool(r["pk"])
            }
            for r in cur.fetchall()
        ]
        
        # Fetch 10 sample preview rows
        cur.execute(f'SELECT * FROM [{table_name}] LIMIT 10;')
        preview_rows = [dict(r) for r in cur.fetchall()]
        
        # Get count
        cur.execute(f'SELECT COUNT(*) FROM [{table_name}];')
        row_count = cur.fetchone()[0]
        
        return {
            "name": meta["name"],
            "type": meta["type"],
            "sql": meta["sql"],
            "row_count": row_count,
            "col_count": len(columns),
            "columns": columns,
            "preview_rows": preview_rows
        }
    finally:
        conn.close()

@app.get("/api/pf/catalog")
def get_pf_catalog():
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM pf_sheet_catalog ORDER BY id ASC;")
        rows = [dict(r) for r in cur.fetchall()]
        return {"total": len(rows), "sheets": rows}
    finally:
        conn.close()

@app.get("/api/pf/mapping")
def get_pf_mapping():
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT m.id, m.raw_table_name, m.refined_table_name, m.status, 
                   c.raw_sheet_name, c.sheet_category, c.row_count, c.col_count, c.notes
            FROM pf_sheet_mapping m
            JOIN pf_sheet_catalog c ON m.raw_table_name = c.raw_table_name
            ORDER BY m.id ASC;
        """)
        rows = [dict(r) for r in cur.fetchall()]
        return {"total": len(rows), "mappings": rows}
    finally:
        conn.close()

@app.get("/api/pf/sheet/{table_name}")
def get_pf_sheet_data(
    table_name: str,
    search: Optional[str] = None,
    limit: int = 50,
    offset: int = 0
):
    # Safety check: table_name must start with raw_pf_
    if not table_name.startswith("raw_pf_"):
        raise HTTPException(status_code=400, detail="Invalid table name. Must be a raw_pf_ table.")
        
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        # Verify table exists in SQLite
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?;", (table_name,))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail=f"Table {table_name} not found in database.")
            
        cur.execute(f'PRAGMA table_info([{table_name}]);')
        columns = [r["name"] for r in cur.fetchall()]
        
        # Build search clause if search provided
        where_sql = ""
        params = []
        if search and search.strip():
            # Search across first 5 text columns
            text_cols = columns[:6]
            clause = " OR ".join([f'[{col}] LIKE ?' for col in text_cols])
            where_sql = f" WHERE {clause} "
            params = [f"%{search.strip()}%"] * len(text_cols)
            
        cur.execute(f'SELECT COUNT(*) FROM [{table_name}]{where_sql};', params)
        total = cur.fetchone()[0]

        if table_name == "refine_docs_extracted":
            aliased_where = re.sub(r'\[([^\]]+)\]', r't.[\1]', where_sql) if where_sql else ""
            cur.execute(f"""
                SELECT t.*, c.output_path AS _doc_output_path, c.relative_path AS _doc_relative_path, c.copy_status AS _doc_copy_status
                FROM [refine_docs_extracted] t
                LEFT JOIN doc_file_catalog c ON c.id = t.file_id
                {aliased_where}
                LIMIT ? OFFSET ?;
            """, params + [limit, offset])
        else:
            cur.execute(f'SELECT * FROM [{table_name}]{where_sql} LIMIT ? OFFSET ?;', params + [limit, offset])
        rows = [dict(r) for r in cur.fetchall()]
        
        return {
            "table": table_name,
            "columns": columns,
            "total": total,
            "limit": limit,
            "offset": offset,
            "rows": rows
        }
    finally:
        conn.close()

@app.get("/api/table/{table_name}/data")
def get_any_table_data(
    table_name: str,
    search: Optional[str] = None,
    filter: Optional[str] = None,
    limit: int = 50,
    offset: int = 0
):
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT name, type FROM sqlite_master WHERE (type='table' OR type='view') AND name=?;", (table_name,))
        meta = cur.fetchone()
        if not meta:
            raise HTTPException(status_code=404, detail=f"Table or view '{table_name}' not found.")
            
        cur.execute(f'PRAGMA table_info([{table_name}]);')
        columns = [r["name"] for r in cur.fetchall()]
        
        conditions = []
        params = []
        if table_name in ("refine_pf_unique_members", "refine_master_unique_employees") and filter:
            filter_map = {
                "active": "confirmed_exit_date IS NULL",
                "exited": "confirmed_exit_date IS NOT NULL",
                "has_uan": "(uan IS NOT NULL AND TRIM(uan) != '')",
                "missing_uan": "(uan IS NULL OR TRIM(uan) = '')",
                "missing_pan": "(pan IS NULL OR TRIM(pan) = '')",
                "missing_aadhaar": "(aadhaar IS NULL OR TRIM(aadhaar) = '')",
                "missing_all3": "(uan IS NULL OR TRIM(uan) = '') AND (pan IS NULL OR TRIM(pan) = '') AND (aadhaar IS NULL OR TRIM(aadhaar) = '')"
            }
            if filter in filter_map:
                conditions.append(f"({filter_map[filter]})")
        elif table_name == "doc_file_catalog" and filter:
            cat_filter_map = {
                "copied": "copy_status = 'COPIED'",
                "unmapped": "copy_status = 'UNMAPPED_NO_EMPID'",
                "unmapped_payslip": "copy_status = 'UNMAPPED_NO_EMPID' AND doc_category = 'PAYSLIP'",
                "unmapped_letters": "copy_status = 'UNMAPPED_NO_EMPID' AND doc_category IN ('OFFER_LETTER', 'EXPERIENCE_RELIEVING')",
                "id_image": "doc_category = 'ID_IMAGE'",
                "excel": "doc_category = 'EXCEL_SHEET'",
                "no_identity": "ingest_status = 'SKIPPED_NO_IDENTITY'",
                "error_empty": "ingest_status IN ('ERROR', 'SKIPPED_EMPTY')",
                "junk": "copy_status = 'SKIPPED_JUNK'"
            }
            if filter in cat_filter_map:
                conditions.append(f"({cat_filter_map[filter]})")
        elif table_name == "refine_docs_unique_profiles" and filter:
            prof_filter_map = {
                "mapped": "(output_folder IS NOT NULL AND TRIM(output_folder) != '')",
                "raw_only": "(output_folder IS NULL OR TRIM(output_folder) = '')",
                "missing_uan": "(uan IS NULL OR TRIM(uan) = '')",
                "missing_pan": "(pan IS NULL OR TRIM(pan) = '')",
                "missing_doj": "(earliest_doj IS NULL OR TRIM(earliest_doj) = '')",
                "exited": "(confirmed_exit_date IS NOT NULL AND TRIM(confirmed_exit_date) != '')",
                "missing_bank": "(bank_account IS NULL OR TRIM(bank_account) = '')"
            }
            if filter in prof_filter_map:
                conditions.append(f"({prof_filter_map[filter]})")

        if search and search.strip():
            # Search across first 8 columns
            search_cols = columns[:8]
            clause = " OR ".join([f'CAST([{col}] AS TEXT) LIKE ?' for col in search_cols])
            conditions.append(f"({clause})")
            params = [f"%{search.strip()}%"] * len(search_cols)

        where_sql = (" WHERE " + " AND ".join(conditions) + " ") if conditions else ""
            
        cur.execute(f'SELECT COUNT(*) FROM [{table_name}]{where_sql};', params)
        total = cur.fetchone()[0]

        if table_name == "refine_docs_extracted":
            aliased_where = re.sub(r'\[([^\]]+)\]', r't.[\1]', where_sql) if where_sql else ""
            cur.execute(f"""
                SELECT t.*, c.output_path AS _doc_output_path, c.relative_path AS _doc_relative_path, c.copy_status AS _doc_copy_status
                FROM [refine_docs_extracted] t
                LEFT JOIN doc_file_catalog c ON c.id = t.file_id
                {aliased_where}
                LIMIT ? OFFSET ?;
            """, params + [limit, offset])
        else:
            cur.execute(f'SELECT * FROM [{table_name}]{where_sql} LIMIT ? OFFSET ?;', params + [limit, offset])
        rows = [dict(r) for r in cur.fetchall()]
        
        return {
            "table": table_name,
            "type": meta["type"],
            "columns": columns,
            "total": total,
            "limit": limit,
            "offset": offset,
            "rows": rows
        }
    finally:
        conn.close()

@app.get("/api/refined/summary")
def get_refined_summary():
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        # Count refined tables
        cur.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name LIKE 'refine_pf_%';")
        total_refined_tables = cur.fetchone()[0]
        
        # Check history rows
        cur.execute("SELECT COUNT(*) FROM refine_pf_all_history;")
        total_history_rows = cur.fetchone()[0]

        cur.execute("SELECT COUNT(*) FROM refine_pf_embedded_exits;")
        embedded_exits_count = cur.fetchone()[0]
        
        cur.execute("""
            SELECT 
                COUNT(*) as total_members,
                COUNT(uan) as with_uan,
                COUNT(pan) as with_pan,
                COUNT(aadhaar) as with_aadhaar,
                SUM(CASE WHEN confirmed_exit_date IS NOT NULL THEN 1 ELSE 0 END) as exited_members,
                SUM(CASE WHEN confirmed_exit_date IS NULL THEN 1 ELSE 0 END) as active_members,
                SUM(CASE WHEN uan IS NULL OR TRIM(uan) = '' THEN 1 ELSE 0 END) as missing_uan,
                SUM(CASE WHEN pan IS NULL OR TRIM(pan) = '' THEN 1 ELSE 0 END) as missing_pan,
                SUM(CASE WHEN aadhaar IS NULL OR TRIM(aadhaar) = '' THEN 1 ELSE 0 END) as missing_aadhaar,
                SUM(CASE WHEN (uan IS NULL OR TRIM(uan) = '') AND (pan IS NULL OR TRIM(pan) = '') AND (aadhaar IS NULL OR TRIM(aadhaar) = '') THEN 1 ELSE 0 END) as missing_all3
            FROM refine_pf_unique_members;
        """)
        stats = dict(cur.fetchone())

        cur.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name LIKE 'refine_master_%';")
        master_tables_count = cur.fetchone()[0]
        unique_master = {}
        if master_tables_count > 0:
            cur.execute("""
                SELECT
                    COUNT(*) as total_members,
                    COUNT(uan) as with_uan,
                    COUNT(pan) as with_pan,
                    COUNT(aadhaar) as with_aadhaar,
                    COUNT(emp_id) as with_emp_id,
                    SUM(CASE WHEN confirmed_exit_date IS NOT NULL THEN 1 ELSE 0 END) as exited_members,
                    SUM(CASE WHEN confirmed_exit_date IS NULL THEN 1 ELSE 0 END) as active_members,
                    SUM(CASE WHEN uan IS NULL OR TRIM(uan) = '' THEN 1 ELSE 0 END) as missing_uan,
                    SUM(CASE WHEN pan IS NULL OR TRIM(pan) = '' THEN 1 ELSE 0 END) as missing_pan,
                    SUM(CASE WHEN aadhaar IS NULL OR TRIM(aadhaar) = '' THEN 1 ELSE 0 END) as missing_aadhaar,
                    SUM(CASE WHEN (uan IS NULL OR TRIM(uan) = '') AND (pan IS NULL OR TRIM(pan) = '') AND (aadhaar IS NULL OR TRIM(aadhaar) = '') THEN 1 ELSE 0 END) as missing_all3
                FROM refine_master_unique_employees;
            """)
            unique_master = dict(cur.fetchone())
        
        return {
            "total_refined_tables": total_refined_tables,
            "total_history_rows": total_history_rows,
            "embedded_exits_count": embedded_exits_count,
            "unique_members": stats,
            "master_tables_count": master_tables_count,
            "unique_master": unique_master
        }
    except Exception as e:
        return {"error": str(e)}
    finally:
        conn.close()

@app.get("/api/docs/summary")
def get_docs_summary():
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        total_files = cur.execute("SELECT COUNT(*) FROM doc_file_catalog;").fetchone()[0]
        parsed_files = cur.execute("SELECT COUNT(*) FROM refine_docs_extracted;").fetchone()[0]
        unique_profiles = cur.execute("SELECT COUNT(*) FROM refine_docs_unique_profiles;").fetchone()[0]
        cat_counts = dict(cur.execute("""
            SELECT
                COUNT(*) AS all_cnt,
                SUM(CASE WHEN copy_status = 'COPIED' THEN 1 ELSE 0 END) AS copied,
                SUM(CASE WHEN copy_status = 'UNMAPPED_NO_EMPID' THEN 1 ELSE 0 END) AS unmapped,
                SUM(CASE WHEN copy_status = 'UNMAPPED_NO_EMPID' AND doc_category = 'PAYSLIP' THEN 1 ELSE 0 END) AS unmapped_payslip,
                SUM(CASE WHEN copy_status = 'UNMAPPED_NO_EMPID' AND doc_category IN ('OFFER_LETTER', 'EXPERIENCE_RELIEVING') THEN 1 ELSE 0 END) AS unmapped_letters,
                SUM(CASE WHEN doc_category = 'ID_IMAGE' THEN 1 ELSE 0 END) AS id_image,
                SUM(CASE WHEN doc_category = 'EXCEL_SHEET' THEN 1 ELSE 0 END) AS excel,
                SUM(CASE WHEN ingest_status = 'SKIPPED_NO_IDENTITY' THEN 1 ELSE 0 END) AS no_identity,
                SUM(CASE WHEN ingest_status IN ('ERROR', 'SKIPPED_EMPTY') THEN 1 ELSE 0 END) AS error_empty,
                SUM(CASE WHEN copy_status = 'SKIPPED_JUNK' THEN 1 ELSE 0 END) AS junk
            FROM doc_file_catalog;
        """).fetchone())
        prof_counts = dict(cur.execute("""
            SELECT
                COUNT(*) AS all_cnt,
                SUM(CASE WHEN output_folder IS NOT NULL AND TRIM(output_folder) != '' THEN 1 ELSE 0 END) AS mapped,
                SUM(CASE WHEN output_folder IS NULL OR TRIM(output_folder) = '' THEN 1 ELSE 0 END) AS raw_only,
                SUM(CASE WHEN uan IS NULL OR TRIM(uan) = '' THEN 1 ELSE 0 END) AS missing_uan,
                SUM(CASE WHEN pan IS NULL OR TRIM(pan) = '' THEN 1 ELSE 0 END) AS missing_pan,
                SUM(CASE WHEN earliest_doj IS NULL OR TRIM(earliest_doj) = '' THEN 1 ELSE 0 END) AS missing_doj,
                SUM(CASE WHEN confirmed_exit_date IS NOT NULL AND TRIM(confirmed_exit_date) != '' THEN 1 ELSE 0 END) AS exited,
                SUM(CASE WHEN bank_account IS NULL OR TRIM(bank_account) = '' THEN 1 ELSE 0 END) AS missing_bank
            FROM refine_docs_unique_profiles;
        """).fetchone())
        return {
            "total_files": total_files,
            "parsed_files": parsed_files,
            "unique_profiles": unique_profiles,
            "skipped_files": total_files - parsed_files,
            "cat_counts": cat_counts,
            "prof_counts": prof_counts
        }
    finally:
        conn.close()

@app.get("/api/refined/embedded-exits")
def get_refined_embedded_exits(search: str = "", limit: int = 50, offset: int = 0):
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        where_clause = ""
        params = []
        if search:
            where_clause = " WHERE emp_name LIKE ? OR uan LIKE ? OR source_sheet_name LIKE ?"
            s_param = f"%{search.strip()}%"
            params = [s_param, s_param, s_param]

        cur.execute(f"SELECT COUNT(*) FROM refine_pf_embedded_exits{where_clause}", params)
        total = cur.fetchone()[0]

        cur.execute(f"""
            SELECT id, emp_name, uan, doj, exit_date, source_sheet_name, raw_excel_row_num, notes 
            FROM refine_pf_embedded_exits{where_clause}
            ORDER BY source_sheet_name, raw_excel_row_num
            LIMIT ? OFFSET ?
        """, params + [limit, offset])
        rows = [dict(r) for r in cur.fetchall()]

        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "rows": rows
        }
    finally:
        conn.close()

class QueryRequest(BaseModel):
    sql: str

@app.post("/api/query")
def execute_sql(req: QueryRequest):
    sql_trimmed = req.sql.strip()
    # Simple security guard: only allow SELECT or PRAGMA statements
    first_word = sql_trimmed.split()[0].upper() if sql_trimmed else ""
    if first_word not in ("SELECT", "PRAGMA", "EXPLAIN", "WITH"):
        raise HTTPException(status_code=400, detail="Only read-only queries (SELECT / PRAGMA) are allowed.")
    
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(sql_trimmed)
        if cur.description:
            columns = [d[0] for d in cur.description]
            rows = [dict(zip(columns, r)) for r in cur.fetchall()]
            return {"columns": columns, "count": len(rows), "rows": rows}
        return {"columns": [], "count": 0, "rows": []}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        conn.close()

# Mount static folder
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="127.0.0.1", port=8000, reload=True)

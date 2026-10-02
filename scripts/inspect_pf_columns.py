import sqlite3
import json
from collections import Counter

conn = sqlite3.connect(r'e:\Metrolabs\repos\MLSCleanup\database\mls_employees.db')
cur = conn.cursor()

cur.execute("SELECT raw_sheet_name, raw_table_name, sheet_category, row_count, col_count, column_list_json FROM pf_sheet_catalog;")
sheets = cur.fetchall()

all_cols = []
sheet_col_map = {}
for name, tbl, cat, rows, cols_cnt, cols_json in sheets:
    cols = json.loads(cols_json)
    sheet_col_map[tbl] = cols
    all_cols.extend([c.lower() for c in cols])

print(f"Total Sheets Analyzed: {len(sheets)}")
col_freq = Counter(all_cols)

print("\n=== TOP COLUMNS ACROSS ALL 40 PF SHEETS ===")
for c, freq in col_freq.most_common(35):
    print(f"  {c:<32}: found in {freq:2d} / 40 sheets")

# Check variations for key fields:
def find_matching_cols(keyword):
    matches = {}
    for tbl, cols in sheet_col_map.items():
        found = [c for c in cols if keyword in c.lower()]
        if found:
            for f in found:
                matches[f] = matches.get(f, 0) + 1
    return matches

print("\n=== VARIATIONS FOR EMPLOYEE NAME ===")
for col, cnt in find_matching_cols("name").items():
    print(f"  {col:<30}: in {cnt:2d} sheets")

print("\n=== VARIATIONS FOR UAN ===")
for col, cnt in find_matching_cols("uan").items():
    print(f"  {col:<30}: in {cnt:2d} sheets")

print("\n=== VARIATIONS FOR JOINING DATE ===")
for col, cnt in (find_matching_cols("join") | find_matching_cols("doj")).items():
    print(f"  {col:<30}: in {cnt:2d} sheets")

print("\n=== VARIATIONS FOR EXIT / RELIEVING DATE ===")
for col, cnt in (find_matching_cols("exit") | find_matching_cols("reliev") | find_matching_cols("lwd")).items():
    print(f"  {col:<30}: in {cnt:2d} sheets")

print("\n=== VARIATIONS FOR ESIC ===")
for col, cnt in find_matching_cols("esi").items():
    print(f"  {col:<30}: in {cnt:2d} sheets")

print("\n=== VARIATIONS FOR WAGES / GROSS / SALARY ===")
for col, cnt in (find_matching_cols("gross") | find_matching_cols("wage") | find_matching_cols("salary")).items():
    print(f"  {col:<30}: in {cnt:2d} sheets")

print("\n=== EXIT REGISTER SHEETS SUMMARY ===")
cur.execute("SELECT raw_sheet_name, raw_table_name, row_count, col_count, column_list_json FROM pf_sheet_catalog WHERE sheet_category = 'EXIT_REGISTER';")
for sname, tbl, rows, cols_cnt, cjson in cur.fetchall():
    print(f"  Sheet '{sname}' ({tbl}): {rows} rows | Columns: {json.loads(cjson)}")

print("\n=== MISC & BULK SHEETS SUMMARY ===")
cur.execute("SELECT raw_sheet_name, raw_table_name, row_count, col_count, column_list_json FROM pf_sheet_catalog WHERE sheet_category IN ('BULK_REGISTER', 'MISC');")
for sname, tbl, rows, cols_cnt, cjson in cur.fetchall():
    print(f"  Sheet '{sname}' ({tbl}): {rows} rows | Columns: {json.loads(cjson)[:12]}")

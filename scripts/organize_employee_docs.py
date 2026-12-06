"""
scripts/organize_employee_docs.py
=================================
Metrolabs Employee Data Cleanup Engine: Organize Mapped Employee Documents
Copies files belonging to profiles in `refine_docs_unique_profiles` that have
a verified `emp_id` into:
    docs/employee_docs/<emp_id>/<filename>

- Leaves data/input/ untouched.
- Unmapped files (no emp_id) remain in data/input/ only (no _UNMAPPED folder).
- Skips junk files (.lnk shortcuts, ~$ / .tmp / .ini).
- Resolves filename collisions inside <emp_id>/ by appending _1, _2, _3...
- Updates doc_file_catalog (resolved_emp_id, output_path, copy_status) and
  refine_docs_unique_profiles (output_folder, output_files_json).
"""

import json
import os
import shutil
import sqlite3
from collections import Counter, defaultdict

DB_PATH = 'docs/mls_employees.db'
INPUT_ROOT = os.path.join('docs', 'raw_docs')
OUTPUT_DOCS_REL = 'employee_docs'
OUTPUT_DOCS_DIR = os.path.join('docs', OUTPUT_DOCS_REL)


def ensure_columns(cur, table, cols_spec):
    existing = {r[1] for r in cur.execute(f"PRAGMA table_info([{table}])").fetchall()}
    for col, ctype in cols_spec:
        if col not in existing:
            cur.execute(f"ALTER TABLE [{table}] ADD COLUMN [{col}] {ctype}")


def unique_dest_name(dest_dir, filename, used_names_lower):
    base, ext = os.path.splitext(filename)
    cand = filename
    idx = 1
    while cand.lower() in used_names_lower or os.path.exists(os.path.join(dest_dir, cand)):
        cand = f"{base}_{idx}{ext}"
        idx += 1
    used_names_lower.add(cand.lower())
    return cand


def main():
    print("=" * 70)
    print("  ORGANIZING MAPPED EMPLOYEE DOCS INTO docs/employee_docs/<emp_id>/")
    print("=" * 70)

    if os.path.exists(OUTPUT_DOCS_DIR):
        shutil.rmtree(OUTPUT_DOCS_DIR)
    os.makedirs(OUTPUT_DOCS_DIR, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    ensure_columns(cur, 'doc_file_catalog', [
        ('resolved_emp_id', 'TEXT'),
        ('output_path', 'TEXT'),
        ('copy_status', 'TEXT'),
    ])
    ensure_columns(cur, 'refine_docs_unique_profiles', [
        ('output_folder', 'TEXT'),
        ('output_files_json', 'TEXT'),
    ])

    # Map file_id -> (cluster_key, emp_id) for profiles that have emp_id
    profiles = [dict(r) for r in cur.execute("SELECT * FROM refine_docs_unique_profiles").fetchall()]
    file_to_profile = {}
    for p in profiles:
        if not p['emp_id']:
            continue
        for fid_str in (p['file_ids'] or '').split(','):
            fid_str = fid_str.strip()
            if fid_str.isdigit():
                file_to_profile[int(fid_str)] = (p['cluster_key'], p['emp_id'])

    catalog_rows = [dict(r) for r in cur.execute("SELECT * FROM doc_file_catalog ORDER BY id").fetchall()]
    used_per_emp = defaultdict(set)
    profile_files = defaultdict(list)
    status_counts = Counter()

    for row in catalog_rows:
        fid = row['id']
        cat = row['doc_category']
        if cat in ('SHORTCUT_LNK', 'TEMP'):
            cur.execute(
                "UPDATE doc_file_catalog SET resolved_emp_id = NULL, output_path = NULL, copy_status = 'SKIPPED_JUNK' WHERE id = ?",
                (fid,)
            )
            status_counts['SKIPPED_JUNK'] += 1
            continue

        if fid not in file_to_profile:
            cur.execute(
                "UPDATE doc_file_catalog SET resolved_emp_id = NULL, output_path = NULL, copy_status = 'UNMAPPED_NO_EMPID' WHERE id = ?",
                (fid,)
            )
            status_counts['UNMAPPED_NO_EMPID'] += 1
            continue

        ckey, emp_id = file_to_profile[fid]
        src_path = os.path.join(INPUT_ROOT, row['source_root'], row['relative_path'])
        emp_dir = os.path.join(OUTPUT_DOCS_DIR, emp_id)
        os.makedirs(emp_dir, exist_ok=True)

        dest_name = unique_dest_name(emp_dir, row['file_name'], used_per_emp[emp_id])
        dest_path = os.path.join(emp_dir, dest_name)
        rel_web_path = f"{OUTPUT_DOCS_REL}/{emp_id}/{dest_name}"

        try:
            shutil.copy2(src_path, dest_path)
            cur.execute(
                "UPDATE doc_file_catalog SET resolved_emp_id = ?, output_path = ?, copy_status = 'COPIED' WHERE id = ?",
                (emp_id, rel_web_path, fid)
            )
            profile_files[ckey].append({
                'file_id': fid,
                'file_name': dest_name,
                'doc_category': cat,
                'output_path': rel_web_path,
            })
            status_counts['COPIED'] += 1
        except Exception as e:
            cur.execute(
                "UPDATE doc_file_catalog SET resolved_emp_id = ?, output_path = NULL, copy_status = 'ERROR', error_message = ? WHERE id = ?",
                (emp_id, str(e)[:200], fid)
            )
            status_counts['ERROR'] += 1

    # Update refine_docs_unique_profiles
    for p in profiles:
        ckey = p['cluster_key']
        if p['emp_id'] and ckey in profile_files:
            out_folder = f"{OUTPUT_DOCS_REL}/{p['emp_id']}"
            files_json = json.dumps(profile_files[ckey], ensure_ascii=False)
            cur.execute(
                "UPDATE refine_docs_unique_profiles SET output_folder = ?, output_files_json = ? WHERE cluster_key = ?",
                (out_folder, files_json, ckey)
            )
        else:
            cur.execute(
                "UPDATE refine_docs_unique_profiles SET output_folder = NULL, output_files_json = NULL WHERE cluster_key = ?",
                (ckey,)
            )

    conn.commit()
    conn.close()

    print(f"  Total catalog rows processed: {len(catalog_rows)}")
    for k, v in status_counts.most_common():
        print(f"    - {k:<20}: {v}")
    print(f"  Employee folders created    : {len(used_per_emp)}")
    print("=" * 70)


if __name__ == '__main__':
    main()

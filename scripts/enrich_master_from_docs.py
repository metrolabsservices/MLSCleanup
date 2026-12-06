"""
scripts/enrich_master_from_docs.py
===================================
Metrolabs Employee Data Cleanup Engine: Confirmed Docs-to-Master Enrichment
Safely backfills missing fields in `refine_master_unique_employees` from
`refine_docs_unique_profiles` using Tier 1 deterministic matching ONLY:
  - Exact `emp_id`, `uan`, or `pan` match (100% certain).

Backfills ONLY NULL fields (never overwrites existing non-NULL values):
  - emp_id, uan, pan
  - earliest_doj, confirmed_exit_date
  - bank_account, bank_ifsc
  - designation, actual_gross, net_take_home
  - output_folder, output_files_json (for UI document modal)

Respects all per-column UNIQUE indexes on refine_master_unique_employees.
"""

import sqlite3

DB_PATH = 'docs/mls_employees.db'


def ensure_columns(cur, table, cols_spec):
    existing = {r[1] for r in cur.execute(f"PRAGMA table_info([{table}])").fetchall()}
    for col, ctype in cols_spec:
        if col not in existing:
            cur.execute(f"ALTER TABLE [{table}] ADD COLUMN [{col}] {ctype}")


def enrich_master_from_docs(db_path=DB_PATH):
    print("=" * 65)
    print("  CONFIRMED DOCS-TO-MASTER ENRICHMENT (TIER 1: EMPID/UAN/PAN)")
    print("=" * 65)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    ensure_columns(cur, 'refine_master_unique_employees', [
        ('output_folder', 'TEXT'),
        ('output_files_json', 'TEXT'),
    ])

    m_rows = [dict(r) for r in cur.execute("SELECT * FROM refine_master_unique_employees").fetchall()]
    d_rows = [dict(r) for r in cur.execute("SELECT * FROM refine_docs_unique_profiles").fetchall()]

    existing_eids = {r['emp_id'] for r in m_rows if r['emp_id']}
    existing_uans = {r['uan'] for r in m_rows if r['uan']}
    existing_pans = {r['pan'] for r in m_rows if r['pan']}

    d_by_eid = {r['emp_id']: r for r in d_rows if r['emp_id']}
    d_by_uan = {r['uan']: r for r in d_rows if r['uan']}
    d_by_pan = {r['pan']: r for r in d_rows if r['pan']}

    enriched_profiles = 0
    added = {
        'emp_id': 0, 'uan': 0, 'pan': 0,
        'earliest_doj': 0, 'confirmed_exit_date': 0,
        'bank_account': 0, 'bank_ifsc': 0,
        'designation': 0, 'actual_gross': 0, 'net_take_home': 0,
        'docs_linked': 0,
    }
    skipped_dup = 0

    for m in m_rows:
        d = (
            d_by_eid.get(m['emp_id'])
            or d_by_uan.get(m['uan'])
            or d_by_pan.get(m['pan'])
        )
        if not d:
            continue

        updates = {}

        # Unique-indexed columns (check global set first)
        if not m['emp_id'] and d['emp_id']:
            if d['emp_id'] in existing_eids:
                skipped_dup += 1
            else:
                updates['emp_id'] = d['emp_id']
                existing_eids.add(d['emp_id'])
                added['emp_id'] += 1

        if not m['uan'] and d['uan']:
            if d['uan'] in existing_uans:
                skipped_dup += 1
            else:
                updates['uan'] = d['uan']
                existing_uans.add(d['uan'])
                added['uan'] += 1

        if not m['pan'] and d['pan']:
            if d['pan'] in existing_pans:
                skipped_dup += 1
            else:
                updates['pan'] = d['pan']
                existing_pans.add(d['pan'])
                added['pan'] += 1

        # Non-unique enrichment columns (fill only NULLs)
        field_map = [
            ('earliest_doj', 'earliest_doj'),
            ('confirmed_exit_date', 'confirmed_exit_date'),
            ('bank_account', 'bank_account'),
            ('bank_ifsc', 'bank_ifsc'),
            ('designation', 'latest_designation'),
            ('actual_gross', 'last_gross'),
            ('net_take_home', 'last_net_pay'),
        ]
        for m_col, d_col in field_map:
            if (m[m_col] is None or str(m[m_col]).strip() == '') and d[d_col] is not None and str(d[d_col]).strip() != '':
                updates[m_col] = d[d_col]
                added[m_col] += 1

        if d['output_folder'] and d['output_files_json']:
            updates['output_folder'] = d['output_folder']
            updates['output_files_json'] = d['output_files_json']
            added['docs_linked'] += 1

        if updates:
            set_clause = ', '.join(f"[{k}] = ?" for k in updates.keys())
            cur.execute(
                f"UPDATE refine_master_unique_employees SET {set_clause} WHERE cluster_key = ?",
                list(updates.values()) + [m['cluster_key']]
            )
            enriched_profiles += 1

    conn.commit()
    conn.close()

    print(f"  - Profiles matched & updated : {enriched_profiles}")
    print(f"  - UANs backfilled            : +{added['uan']}")
    print(f"  - PANs backfilled            : +{added['pan']}")
    print(f"  - DOJs backfilled            : +{added['earliest_doj']}")
    print(f"  - Exit dates backfilled      : +{added['confirmed_exit_date']}")
    print(f"  - Bank accounts backfilled   : +{added['bank_account']}")
    print(f"  - IFSCs backfilled           : +{added['bank_ifsc']}")
    print(f"  - Designations backfilled    : +{added['designation']}")
    print(f"  - Docs linked for UI modal   : {added['docs_linked']}")
    if skipped_dup:
        print(f"  - Skipped (ID already assigned to another profile): {skipped_dup}")
    print("=" * 65)


if __name__ == '__main__':
    enrich_master_from_docs()

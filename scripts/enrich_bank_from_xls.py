"""
scripts/enrich_bank_from_xls.py
===============================
Metrolabs Employee Data Cleanup Engine: Legacy .xls Salary Bank Sheet Parser & Enrichment
1. Parses all 46 .xls ICICI salary payout sheets in doc_file_catalog using xlrd.
2. Stores all parsed payout rows in `refine_xls_payouts` and updates
   `doc_file_catalog.ingest_status` from SKIPPED_LEGACY_XLS -> PARSED.
3. Backfills missing `bank_account` and `bank_ifsc` in `refine_master_unique_employees`
   for exact unique `norm_name` matches (never overwriting existing non-NULL values).
"""

import os
import re
import sqlite3
from collections import defaultdict
import pandas as pd
import xlrd

DB_PATH = 'docs/mls_employees.db'
RAW_DOCS_DIR = os.path.join('docs', 'raw_docs')


def norm_str(val):
    if not val:
        return ''
    return re.sub(r'\s+', ' ', re.sub(r'[^A-Z0-9 ]', ' ', str(val).upper().strip())).strip()


def clean_bank_acc(val):
    if val is None:
        return None
    s = str(val).strip()
    if s.endswith('.0'):
        s = s[:-2]
    digits = ''.join(c for c in s if c.isdigit())
    return digits if len(digits) >= 8 else None


def clean_ifsc(val):
    if not val:
        return None
    s = re.sub(r'\s+', '', str(val).strip().upper())
    return s if re.match(r'^[A-Z]{4}0[A-Z0-9]{6}$', s) else None


def clean_amount(val):
    if val is None or str(val).strip() == '':
        return None
    try:
        return round(float(str(val).replace(',', '').strip()), 2)
    except Exception:
        return None


def enrich_bank_from_xls(db_path=DB_PATH):
    print("=" * 65)
    print("  LEGACY .XLS BANK PAYOUT PARSER & MASTER BANK ENRICHMENT")
    print("=" * 65)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    xls_files = cur.execute("""
        SELECT id, source_root, relative_path, file_name
        FROM doc_file_catalog
        WHERE file_ext = '.xls'
        ORDER BY id
    """).fetchall()

    payout_rows = []
    parsed_files = 0

    for f in xls_files:
        path = os.path.join(RAW_DOCS_DIR, f['source_root'], f['relative_path'])
        if not os.path.exists(path):
            continue
        try:
            wb = xlrd.open_workbook(path)
            file_had_rows = False
            for sname in wb.sheet_names():
                ws = wb.sheet_by_name(sname)
                if ws.nrows == 0:
                    continue
                hdr_idx = None
                for r in range(min(10, ws.nrows)):
                    vals = [str(ws.cell_value(r, c)).strip() for c in range(ws.ncols)]
                    joined = ' '.join(vals).lower()
                    if any(k in joined for k in ('beneficiary', 'ifsc', 'account')):
                        hdr_idx = r
                        break
                if hdr_idx is None:
                    continue

                hdrs = [str(ws.cell_value(hdr_idx, c)).strip().lower() for c in range(ws.ncols)]
                col_idx = {}
                for ci, h in enumerate(hdrs):
                    if 'beneficiary name' in h or h == 'name':
                        col_idx['name'] = ci
                    elif 'beneficiary ac' in h or 'account' in h:
                        col_idx['acc'] = ci
                    elif 'ifsc' in h:
                        col_idx['ifsc'] = ci
                    elif h in ('amt', 'amount'):
                        col_idx['amt'] = ci
                    elif 'date' in h:
                        col_idx['date'] = ci

                for r in range(hdr_idx + 1, ws.nrows):
                    bname = str(ws.cell_value(r, col_idx['name'])).strip() if 'name' in col_idx else ''
                    bacc = clean_bank_acc(ws.cell_value(r, col_idx['acc'])) if 'acc' in col_idx else None
                    bifsc = clean_ifsc(ws.cell_value(r, col_idx['ifsc'])) if 'ifsc' in col_idx else None
                    bamt = clean_amount(ws.cell_value(r, col_idx['amt'])) if 'amt' in col_idx else None
                    bdate = str(ws.cell_value(r, col_idx['date'])).strip() if 'date' in col_idx else None
                    if not bname and not bacc:
                        continue
                    file_had_rows = True
                    payout_rows.append({
                        'file_id': f['id'],
                        'file_name': f['file_name'],
                        'beneficiary_name': bname.title() if bname else None,
                        'norm_name': norm_str(bname),
                        'bank_account': bacc,
                        'bank_ifsc': bifsc,
                        'amount': bamt,
                        'payout_date': bdate,
                    })

            if file_had_rows:
                cur.execute(
                    "UPDATE doc_file_catalog SET ingest_status = 'PARSED', error_message = NULL WHERE id = ?",
                    (f['id'],)
                )
                parsed_files += 1
        except Exception as e:
            cur.execute(
                "UPDATE doc_file_catalog SET ingest_status = 'ERROR', error_message = ? WHERE id = ?",
                (str(e)[:200], f['id'])
            )

    df_xls = pd.DataFrame(payout_rows)
    cur.execute("DROP TABLE IF EXISTS refine_xls_payouts")
    df_xls.to_sql('refine_xls_payouts', conn, if_exists='replace', index=False)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_xls_norm ON refine_xls_payouts(norm_name)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_xls_acc ON refine_xls_payouts(bank_account)")

    # Aggregate bank_account & bank_ifsc by norm_name (latest non-null)
    bank_by_norm = {}
    for r in payout_rows:
        if r['norm_name'] and (r['bank_account'] or r['bank_ifsc']):
            bank_by_norm[r['norm_name']] = (r['bank_account'], r['bank_ifsc'])

    # Backfill refine_master_unique_employees ONLY for unique norm_name matches
    m_rows = [dict(r) for r in cur.execute("SELECT * FROM refine_master_unique_employees").fetchall()]
    norm_counts = defaultdict(int)
    for m in m_rows:
        if m['norm_name']:
            norm_counts[m['norm_name']] += 1

    enriched = 0
    added_acc, added_ifsc = 0, 0
    for m in m_rows:
        n = m['norm_name']
        if not n or norm_counts[n] != 1 or n not in bank_by_norm:
            continue
        acc, ifsc = bank_by_norm[n]
        new_acc = m['bank_account'] or acc
        new_ifsc = m['bank_ifsc'] or ifsc
        if new_acc != m['bank_account'] or new_ifsc != m['bank_ifsc']:
            cur.execute("""
                UPDATE refine_master_unique_employees
                SET bank_account = ?, bank_ifsc = ?
                WHERE cluster_key = ?
            """, (new_acc, new_ifsc, m['cluster_key']))
            enriched += 1
            if not m['bank_account'] and new_acc:
                added_acc += 1
            if not m['bank_ifsc'] and new_ifsc:
                added_ifsc += 1

    conn.commit()
    conn.close()

    print(f"  - .xls files parsed         : {parsed_files} / {len(xls_files)}")
    print(f"  - refine_xls_payouts rows   : {len(df_xls)}")
    print(f"  - Master profiles enriched  : {enriched}")
    print(f"  - Bank accounts backfilled  : +{added_acc}")
    print(f"  - IFSCs backfilled          : +{added_ifsc}")
    print("=" * 65)


if __name__ == '__main__':
    enrich_bank_from_xls()

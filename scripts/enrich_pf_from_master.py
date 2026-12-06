"""
scripts/enrich_pf_from_master.py
=================================
Metrolabs Employee Data Cleanup Engine: Confirmed Master-to-PF ID Backfill
Safely backfills missing UAN, PAN, and Aadhaar in `refine_pf_unique_members`
from `raw_master_employees` ONLY when confirmed by:
  1. Exact normalized Name match, AND
  2. At least one secondary anchor (UAN, PAN, Aadhaar, Bank Account, Mobile,
     DOJ, or Father Name).

Never overwrites existing non-NULL statutory IDs in `refine_pf_unique_members`
and never introduces duplicate UAN/PAN/Aadhaar across profiles.
"""

import re
import sqlite3
from collections import defaultdict
import pandas as pd

DB_PATH = 'database/mls_employees.db'


def norm_str(val):
    if not val:
        return ''
    s = re.sub(r'[^A-Z0-9 ]', ' ', str(val).upper().strip())
    return re.sub(r'\s+', ' ', s).strip()


def digits_only(val):
    if not val:
        return None
    s = str(val).strip()
    if s.endswith('.0'):
        s = s[:-2]
    d = ''.join(c for c in s if c.isdigit())
    return d if d else None


def valid_uan(val):
    d = digits_only(val)
    return d if d and len(d) == 12 else None


def valid_pan(val):
    if not val:
        return None
    s = re.sub(r'\s+', '', str(val).strip().upper())
    return s if re.match(r'^[A-Z]{5}[0-9]{4}[A-Z]$', s) else None


def valid_aadhaar(val):
    d = digits_only(val)
    return d if d and len(d) == 12 else None


def clean_date(val):
    if not val or str(val).strip() in ('', '-', 'None', 'nan', 'NaT'):
        return None
    s = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', str(val).strip(), flags=re.IGNORECASE)
    is_iso = bool(re.match(r'^\d{4}-\d{2}-\d{2}', s))
    dt = pd.to_datetime(s, errors='coerce', dayfirst=not is_iso)
    if pd.isna(dt):
        dt = pd.to_datetime(s, errors='coerce', dayfirst=is_iso)
    return dt.strftime('%Y-%m-%d') if not pd.isna(dt) else None


def get_anchors(pf_row, master_row):
    """Return list of matching secondary anchors between a PF profile and a Master row."""
    anchors = []
    if pf_row['uan'] and master_row['uan'] == pf_row['uan']:
        anchors.append('UAN')
    if pf_row['pan'] and master_row['pan'] == pf_row['pan']:
        anchors.append('PAN')
    if pf_row['aadhaar'] and master_row['aadhaar'] == pf_row['aadhaar']:
        anchors.append('AADHAAR')

    pf_bank_raw = str(pf_row['bank_account'] or '').strip().upper()
    pf_bank = digits_only(pf_bank_raw)
    if pf_bank and master_row['bank']:
        if pf_bank == master_row['bank'] or pf_bank.lstrip('0') == master_row['bank'].lstrip('0'):
            anchors.append('BANK')
        elif 'X' in pf_bank_raw and len(pf_bank) >= 6 and master_row['bank'].startswith(pf_bank):
            anchors.append('BANK_PREFIX')

    pf_ifsc = re.sub(r'\s+', '', str(pf_row['bank_ifsc'] or '').strip().upper())
    if pf_ifsc and len(pf_ifsc) >= 8 and pf_ifsc == master_row['ifsc']:
        anchors.append('IFSC')

    pf_mob = digits_only(pf_row['mobile'])
    if pf_mob and len(pf_mob) >= 10 and pf_mob[-10:] in master_row['mobiles']:
        anchors.append('MOBILE')

    if pf_row['earliest_pf_doj'] and pf_row['earliest_pf_doj'] in master_row['dojs']:
        anchors.append('DOJ')

    if pf_row['dob'] and master_row['dob'] and pf_row['dob'] == master_row['dob']:
        anchors.append('DOB')

    if pf_row['father_name'] and master_row['father'] and norm_str(pf_row['father_name']) == master_row['father']:
        anchors.append('FATHER')

    return anchors


def enrich_pf_from_master(db_path=DB_PATH):
    print("=" * 65)
    print("  CONFIRMED MASTER-TO-PF ID ENRICHMENT (MULTI-ANCHOR ONLY)")
    print("=" * 65)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    pf_members = [dict(r) for r in cur.execute("SELECT * FROM refine_pf_unique_members").fetchall()]

    existing_uans = {r['uan'] for r in pf_members if r['uan']}
    existing_pans = {r['pan'] for r in pf_members if r['pan']}
    existing_aads = {r['aadhaar'] for r in pf_members if r['aadhaar']}

    by_norm = defaultdict(list)
    for r in cur.execute("""
        SELECT excel_row_num, [Name], [UAN.NO], [Pan Card], [Aadhar Number],
               [Father Name], [Bank Account Number], [IFSC Code], [Date of Birth],
               [Contact Number], [Contact Number 2],
               [DATE OF JOINING (PF)], [Actual DOJ], [Document DOJ]
        FROM raw_master_employees
        WHERE [Name] IS NOT NULL
    """):
        n = norm_str(r['Name'])
        if not n:
            continue
        mobiles = set()
        for col in ('Contact Number', 'Contact Number 2'):
            d = digits_only(r[col])
            if d and len(d) >= 10:
                mobiles.add(d[-10:])
        dojs = {
            d for d in (
                clean_date(r['DATE OF JOINING (PF)']),
                clean_date(r['Actual DOJ']),
                clean_date(r['Document DOJ']),
            ) if d
        }
        by_norm[n].append({
            'row': r['excel_row_num'],
            'uan': valid_uan(r['UAN.NO']),
            'pan': valid_pan(r['Pan Card']),
            'aadhaar': valid_aadhaar(r['Aadhar Number']),
            'father': norm_str(r['Father Name']),
            'bank': digits_only(r['Bank Account Number']),
            'ifsc': re.sub(r'\s+', '', str(r['IFSC Code'] or '').strip().upper()),
            'dob': clean_date(r['Date of Birth']),
            'mobiles': mobiles,
            'dojs': dojs,
        })

    enriched_profiles = 0
    added_uan, added_pan, added_aad = 0, 0, 0
    skipped_dup = 0

    for p in pf_members:
        matches = by_norm.get(norm_str(p['emp_name']), [])
        if not matches:
            continue

        confirmed_matches = [m for m in matches if get_anchors(p, m)]
        if not confirmed_matches:
            continue

        new_uan, new_pan, new_aad = p['uan'], p['pan'], p['aadhaar']
        changed = False

        if not new_uan:
            cand = next((m['uan'] for m in confirmed_matches if m['uan']), None)
            if cand:
                if cand in existing_uans:
                    skipped_dup += 1
                else:
                    new_uan = cand
                    existing_uans.add(cand)
                    added_uan += 1
                    changed = True

        if not new_pan:
            cand = next((m['pan'] for m in confirmed_matches if m['pan']), None)
            if cand:
                if cand in existing_pans:
                    skipped_dup += 1
                else:
                    new_pan = cand
                    existing_pans.add(cand)
                    added_pan += 1
                    changed = True

        if not new_aad:
            cand = next((m['aadhaar'] for m in confirmed_matches if m['aadhaar']), None)
            if cand:
                if cand in existing_aads:
                    skipped_dup += 1
                else:
                    new_aad = cand
                    existing_aads.add(cand)
                    added_aad += 1
                    changed = True

        if changed:
            cur.execute("""
                UPDATE refine_pf_unique_members
                SET uan = ?, pan = ?, aadhaar = ?
                WHERE cluster_key = ?
            """, (new_uan, new_pan, new_aad, p['cluster_key']))
            enriched_profiles += 1

    conn.commit()
    conn.close()

    print(f"  - Profiles enriched : {enriched_profiles}")
    print(f"  - UANs backfilled   : +{added_uan}")
    print(f"  - PANs backfilled   : +{added_pan}")
    print(f"  - Aadhaars backfilled: +{added_aad}")
    if skipped_dup:
        print(f"  - Skipped (ID already assigned to another profile): {skipped_dup}")
    print("=" * 65)


if __name__ == '__main__':
    enrich_pf_from_master()

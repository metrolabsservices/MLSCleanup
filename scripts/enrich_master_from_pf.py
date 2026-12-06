"""
scripts/enrich_master_from_pf.py
=================================
Metrolabs Employee Data Cleanup Engine: Confirmed PF-to-Master Enrichment
Safely backfills missing UAN, PAN, Aadhaar, and confirmed_exit_date in
`refine_master_unique_employees` from `refine_pf_unique_members` ONLY when:
  - Tier 1: Matched directly by valid UAN, PAN, or Aadhaar (100% certain), OR
  - Tier 2: Unique normalized Name in both tables + >=1 secondary anchor
            (Bank, Bank Prefix, IFSC, Mobile, DOJ, DOB, or Father Name).

Respects all per-column UNIQUE indexes on refine_master_unique_employees.
Never overwrites existing non-NULL statutory IDs or exit dates.
"""

import re
import sqlite3
from collections import defaultdict

DB_PATH = 'docs/mls_employees.db'


def norm_str(val):
    if not val:
        return ''
    return re.sub(r'\s+', ' ', re.sub(r'[^A-Z0-9 ]', ' ', str(val).upper().strip())).strip()


def digits_only(val):
    if not val:
        return None
    d = ''.join(ch for ch in str(val) if ch.isdigit())
    return d if d else None


def get_secondary_anchors(m, p):
    anchors = []
    mb, pb = digits_only(m['bank_account']), digits_only(p['bank_account'])
    pb_raw = str(p['bank_account'] or '').upper()
    if mb and pb:
        if mb == pb or mb.lstrip('0') == pb.lstrip('0'):
            anchors.append('BANK')
        elif 'X' in pb_raw and len(pb) >= 6 and mb.startswith(pb):
            anchors.append('BANK_PREFIX')
    if m['bank_ifsc'] and p['bank_ifsc'] and m['bank_ifsc'] == p['bank_ifsc']:
        anchors.append('IFSC')
    if m['mobile'] and p['mobile'] and m['mobile'] == p['mobile']:
        anchors.append('MOBILE')
    if p['earliest_pf_doj'] and p['earliest_pf_doj'] in {m['earliest_doj'], m['pf_doj'], m['actual_doj']}:
        anchors.append('DOJ')
    if m['dob'] and p['dob'] and m['dob'] == p['dob']:
        anchors.append('DOB')
    if m['father_name'] and p['father_name'] and norm_str(m['father_name']) == norm_str(p['father_name']):
        anchors.append('FATHER')
    return anchors


def enrich_master_from_pf(db_path=DB_PATH):
    print("=" * 65)
    print("  CONFIRMED PF-TO-MASTER ENRICHMENT (TIER 1 ID + TIER 2 ANCHOR)")
    print("=" * 65)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    m_rows = [dict(r) for r in cur.execute("SELECT * FROM refine_master_unique_employees").fetchall()]
    p_rows = [dict(r) for r in cur.execute("SELECT * FROM refine_pf_unique_members").fetchall()]

    existing_uans = {r['uan'] for r in m_rows if r['uan']}
    existing_pans = {r['pan'] for r in m_rows if r['pan']}
    existing_aads = {r['aadhaar'] for r in m_rows if r['aadhaar']}

    p_by_uan = {r['uan']: r for r in p_rows if r['uan']}
    p_by_pan = {r['pan']: r for r in p_rows if r['pan']}
    p_by_aad = {r['aadhaar']: r for r in p_rows if r['aadhaar']}
    p_by_norm = defaultdict(list)
    for r in p_rows:
        if r['norm_name']:
            p_by_norm[r['norm_name']].append(r)

    m_norm_counts = defaultdict(int)
    for r in m_rows:
        if r['norm_name']:
            m_norm_counts[r['norm_name']] += 1

    enriched_profiles = 0
    added_uan, added_pan, added_aad, added_exit = 0, 0, 0, 0
    skipped_dup = 0

    for m in m_rows:
        # Tier 1: Direct statutory ID match
        p = p_by_uan.get(m['uan']) or p_by_pan.get(m['pan']) or p_by_aad.get(m['aadhaar'])

        # Tier 2: Unique normalized name in both tables + >=1 secondary anchor
        if not p:
            cands = p_by_norm.get(m['norm_name'], [])
            if len(cands) == 1 and m_norm_counts[m['norm_name']] == 1:
                if get_secondary_anchors(m, cands[0]):
                    p = cands[0]

        if not p:
            continue

        new_uan = m['uan']
        new_pan = m['pan']
        new_aad = m['aadhaar']
        new_exit = m['confirmed_exit_date']
        changed = False

        if not new_uan and p['uan']:
            if p['uan'] in existing_uans:
                skipped_dup += 1
            else:
                new_uan = p['uan']
                existing_uans.add(p['uan'])
                added_uan += 1
                changed = True

        if not new_pan and p['pan']:
            if p['pan'] in existing_pans:
                skipped_dup += 1
            else:
                new_pan = p['pan']
                existing_pans.add(p['pan'])
                added_pan += 1
                changed = True

        if not new_aad and p['aadhaar']:
            if p['aadhaar'] in existing_aads:
                skipped_dup += 1
            else:
                new_aad = p['aadhaar']
                existing_aads.add(p['aadhaar'])
                added_aad += 1
                changed = True

        if not new_exit and p['confirmed_exit_date']:
            new_exit = p['confirmed_exit_date']
            added_exit += 1
            changed = True

        if changed:
            cur.execute("""
                UPDATE refine_master_unique_employees
                SET uan = ?, pan = ?, aadhaar = ?, confirmed_exit_date = ?
                WHERE cluster_key = ?
            """, (new_uan, new_pan, new_aad, new_exit, m['cluster_key']))
            enriched_profiles += 1

    conn.commit()
    conn.close()

    print(f"  - Profiles enriched    : {enriched_profiles}")
    print(f"  - UANs backfilled      : +{added_uan}")
    print(f"  - PANs backfilled      : +{added_pan}")
    print(f"  - Aadhaars backfilled  : +{added_aad}")
    print(f"  - Exit dates backfilled: +{added_exit}")
    if skipped_dup:
        print(f"  - Skipped (ID already assigned to another profile): {skipped_dup}")
    print("=" * 65)


if __name__ == '__main__':
    enrich_master_from_pf()

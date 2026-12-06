"""
scripts/refine_pf_tables.py
===========================
Metrolabs Employee Data Cleanup Engine: Stage 2
Standardizes all 40 raw PF sheets into canonical refine_pf_* tables,
creates unified refine_pf_all_history, and builds the deduplicated
refine_pf_unique_members profile table.
"""

import sqlite3
import re
import json
from collections import defaultdict
import pandas as pd
from datetime import datetime

DB_PATH = 'database/mls_employees.db'

def clean_str(val):
    if val is None or pd.isna(val):
        return None
    s = str(val).strip()
    if not s or s.lower() in ['none', 'nan', 'null', '-', 'n/a', 'na', 'not provided', 'nil']:
        return None
    return s

def clean_name(val):
    s = clean_str(val)
    if not s:
        return None, None
    s = re.sub(r'^(mr|ms|mrs|dr)\.?\s+', '', s, flags=re.IGNORECASE)
    s = re.sub(r'\s+', ' ', s).strip()
    # Title Case
    title_name = s.title()
    # Normalized for matching: alphanumeric + single spaces uppercase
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

def clean_pan(val):
    s = clean_str(val)
    if not s:
        return None
    s = s.upper().replace(' ', '')
    m = re.search(r'[A-Z]{5}[0-9]{4}[A-Z]', s)
    if m:
        return m.group(0)
    return None

def clean_aadhaar(val):
    s = clean_str(val)
    if not s:
        return None
    if s.endswith('.0'):
        s = s[:-2]
    digits = ''.join(c for c in s if c.isdigit())
    if len(digits) == 12:
        return digits
    return None

def clean_date(val):
    s = clean_str(val)
    if not s:
        return None
    # Reject non-date text like 'Still Continuing', 'CONTINUE PAYROLL', 'working', etc.
    s_lower = s.lower()
    if any(k in s_lower for k in ['continu', 'working', 'active', 'present', 'running', 'payroll', 'current']):
        return None
    # Fix known typos like '2812-2022' -> '2022-12-28'
    if s == '2812-2022':
        return '2022-12-28'
    s_cleaned = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', s, flags=re.IGNORECASE)
    is_iso = bool(re.match(r'^\d{4}-\d{2}-\d{2}', s_cleaned))
    try:
        dt = pd.to_datetime(s_cleaned, errors='coerce', dayfirst=not is_iso)
        if pd.isna(dt):
            dt = pd.to_datetime(s_cleaned, errors='coerce', dayfirst=is_iso)
        if not pd.isna(dt) and 1950 <= dt.year <= 2035:
            return dt.strftime('%Y-%m-%d')
    except Exception:
        pass
    if len(s) >= 10 and (s[4] == '-' or s[2] == '-'):
        try:
            dt = pd.to_datetime(s[:10], errors='coerce')
            if not pd.isna(dt) and 1950 <= dt.year <= 2035:
                return dt.strftime('%Y-%m-%d')
        except Exception:
            pass
    return None

def clean_number(val):
    if val is None or pd.isna(val):
        return None
    try:
        s = str(val).replace(',', '').strip()
        num = float(s)
        return round(num, 2)
    except Exception:
        return None

def find_col(row_dict, candidates):
    """Finds first matching candidate column name case-insensitively."""
    lower_map = {k.lower(): k for k in row_dict.keys()}
    for cand in candidates:
        if cand.lower() in lower_map:
            val = row_dict[lower_map[cand.lower()]]
            if val is not None and not pd.isna(val):
                return val
    return None

def main():
    print("=" * 60)
    print("  STAGE 2: PF TABLES STANDARDIZATION & REFINEMENT")
    print("=" * 60)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # 1. Read sheet catalog
    cursor.execute("""
        SELECT raw_sheet_name, raw_table_name, sheet_category, period_year, period_month, row_count, col_count
        FROM pf_sheet_catalog
        ORDER BY id
    """)
    catalog_rows = cursor.fetchall()
    print(f"Found {len(catalog_rows)} raw PF tables in catalog.")

    all_history_records = []
    refined_count = 0

    for cat in catalog_rows:
        raw_table = cat['raw_table_name']
        refined_table = raw_table.replace('raw_pf_', 'refine_pf_')
        sheet_cat = cat['sheet_category']
        p_year = cat['period_year']
        p_month = cat['period_month']

        # Fetch all raw rows ordered by excel_row_num so embedded sub-table boundaries are respected
        try:
            raw_data = pd.read_sql_query(f"SELECT * FROM {raw_table} ORDER BY excel_row_num", conn)
        except Exception as e:
            print(f"  [ERROR] Reading {raw_table}: {e}")
            continue

        refined_rows = []
        for _, row in raw_data.iterrows():
            r = row.to_dict()

            # Stop before embedded exit sub-tables at the bottom of monthly PF sheets
            if sheet_cat == 'MONTHLY_PF' and int(r.get('excel_row_num') or 0) >= 12:
                row_str = ' '.join(
                    str(v).strip().lower()
                    for k, v in r.items()
                    if k != 'excel_row_num' and v is not None and str(v).strip() != ''
                )
                if ('relieving' in row_str or 'exit date' in row_str) and ('name' in row_str or 'employee' in row_str):
                    break

            # Name extraction
            name_raw = find_col(r, [
                'name_of_the_employee', 'employee_name', 'name', 
                'name_of_the_employee_1', 'name_1'
            ])
            emp_name, norm_name = clean_name(name_raw)

            # Skip header remnants, ghost headers, or purely blank rows with no name
            if not emp_name or norm_name in ['NAME OF THE EMPLOYEE', 'EMPLOYEE NAME', 'NAME']:
                continue

            # UAN extraction
            uan_raw = find_col(r, ['uan_no', 'uan'])
            uan = clean_uan(uan_raw)

            # PAN extraction
            pan_raw = find_col(r, ['pan_card', 'pan_number', 'pan'])
            pan = clean_pan(pan_raw)

            # Aadhaar extraction
            aadhaar_raw = find_col(r, ['aadhar_number', 'aadhaar', 'aadhar'])
            aadhaar = clean_aadhaar(aadhaar_raw)

            # DOJ extraction
            doj_raw = find_col(r, ['date_of_joining', 'joining_date', 'from_date', 'doj'])
            doj = clean_date(doj_raw)

            # Exit Date extraction
            exit_raw = find_col(r, [
                'exit_date', 'relieving_date', 'final_exits_dates', 
                'exit', 'last_working_date', 'to_date', 'doe', 'date_of_exit'
            ])
            exit_date = clean_date(exit_raw)

            # Employee ID
            emp_id = clean_str(find_col(r, ['employee_id']))

            # Personal & Contact
            father_name = clean_str(find_col(r, ['father_name', 'father_s_husband_s_name', 'father_husband_name']))
            dob = clean_date(find_col(r, ['date_of_birth', 'dob']))
            gender = clean_str(find_col(r, ['gender']))
            marital_status = clean_str(find_col(r, ['marital_status']))
            blood_group = clean_str(find_col(r, ['blood_group']))
            mobile = clean_str(find_col(r, ['contact_number', 'contact_number_2', 'mobile', 'phone']))

            # Addresses
            perm_addr = clean_str(find_col(r, ['permanent_address']))
            temp_addr = clean_str(find_col(r, ['temporary_address']))

            # Bank details
            bank_name = clean_str(find_col(r, ['bank_name']))
            bank_acc = clean_str(find_col(r, ['bank_account_number', 'bank_account']))
            bank_ifsc = clean_str(find_col(r, ['ifsc_code']))
            bank_combo = clean_str(find_col(r, ['bank_account_no_ifsc_code']))
            if bank_combo and not bank_ifsc:
                m_ifsc = re.search(r'IFSC:?\s*([A-Z]{4}0[A-Z0-9]{6})', bank_combo, re.IGNORECASE)
                if m_ifsc:
                    bank_ifsc = m_ifsc.group(1).upper()
                if not bank_acc and ',' in bank_combo:
                    bank_acc = bank_combo.split(',')[0].strip()

            # Financials
            gross = clean_number(find_col(r, [
                'actual_gross', 'actual_monthly_gross', 'fixed_monthly_gross', 
                'earned_gross', 'salary', 'ctc'
            ]))
            net = clean_number(find_col(r, ['net_take_home', 'net_earnings', 'take_home']))
            basic = clean_number(find_col(r, ['basic', 'earned_basic']))
            pf_ded = clean_number(find_col(r, ['pf_deduction', 'pf']))
            esic = clean_str(find_col(r, ['esic_no', 'esic_number']))

            raw_row_num = int(r.get('excel_row_num', 0))

            rec = {
                'emp_name': emp_name,
                'norm_name': norm_name,
                'emp_id': emp_id,
                'uan': uan,
                'pan': pan,
                'aadhaar': aadhaar,
                'doj': doj,
                'exit_date': exit_date,
                'father_name': father_name,
                'dob': dob,
                'gender': gender,
                'marital_status': marital_status,
                'blood_group': blood_group,
                'mobile': mobile,
                'permanent_address': perm_addr,
                'temporary_address': temp_addr,
                'bank_name': bank_name,
                'bank_account': bank_acc,
                'bank_ifsc': bank_ifsc,
                'gross_salary': gross,
                'net_salary': net,
                'basic': basic,
                'pf_deduction': pf_ded,
                'esi_number': esic,
                'raw_table_name': raw_table,
                'raw_excel_row_num': raw_row_num,
                'sheet_category': sheet_cat,
                'period_year': p_year,
                'period_month': p_month
            }
            refined_rows.append(rec)
            all_history_records.append(rec)

        # Write canonical refined sheet table
        df_refined = pd.DataFrame(refined_rows)
        cursor.execute(f"DROP TABLE IF EXISTS {refined_table}")
        df_refined.to_sql(refined_table, conn, if_exists='replace', index=False)

        # Update pf_sheet_catalog refined_table_name & pf_sheet_mapping
        cursor.execute("""
            UPDATE pf_sheet_catalog
            SET refined_table_name = ?
            WHERE raw_table_name = ?
        """, (refined_table, raw_table))

        cursor.execute("DELETE FROM pf_sheet_mapping WHERE raw_table_name = ?", (raw_table,))
        cursor.execute("""
            INSERT INTO pf_sheet_mapping (raw_table_name, refined_table_name, status, mapping_rules_json)
            VALUES (?, ?, 'REFINED', ?)
        """, (
            raw_table, 
            refined_table, 
            json.dumps({"rows_refined": len(refined_rows), "timestamp": datetime.now().isoformat()})
        ))

        refined_count += 1
        print(f"  [OK] {raw_table} -> {refined_table} ({len(refined_rows)} rows)")

    conn.commit()
    print(f"\nRefined all {refined_count} individual sheet tables successfully.")

    # 2. Build refine_pf_all_history
    print("\nBuilding consolidated 'refine_pf_all_history'...")
    df_all_history = pd.DataFrame(all_history_records)
    cursor.execute("DROP TABLE IF EXISTS refine_pf_all_history")
    df_all_history.to_sql('refine_pf_all_history', conn, if_exists='replace', index=False)
    
    # Create indexes for rapid cross-matching
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_hist_norm_name ON refine_pf_all_history(norm_name)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_hist_pan ON refine_pf_all_history(pan)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_hist_uan ON refine_pf_all_history(uan)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_hist_aadhaar ON refine_pf_all_history(aadhaar)")
    conn.commit()
    print(f"  [OK] refine_pf_all_history created with {len(df_all_history)} records & indexes.")

    # 3. Build refine_pf_unique_members via Transitive Identity Resolution (Union-Find)
    print("\nBuilding deduplicated 'refine_pf_unique_members' via Transitive Identity Clustering...")
    
    # We use Disjoint Set Union (Union-Find) across all PF records:
    # 1. Any records sharing a valid 12-digit UAN are the SAME individual.
    # 2. Any records sharing a valid 10-char PAN are the SAME individual.
    # 3. Any records sharing a valid 12-digit Aadhaar are the SAME individual.
    # 4. Records with NO statutory IDs that uniquely match an established name are unified.
    N = len(all_history_records)
    parent = list(range(N))

    def find(i):
        path = []
        while parent[i] != i:
            path.append(i)
            i = parent[i]
        for node in path:
            parent[node] = i
        return i

    def union(i, j):
        root_i = find(i)
        root_j = find(j)
        if root_i != root_j:
            parent[root_i] = root_j

    # Link by 12-digit UAN
    uan_to_idxs = defaultdict(list)
    for idx, r in enumerate(all_history_records):
        uan = r.get('uan')
        if uan and len(str(uan).strip()) == 12:
            uan_to_idxs[str(uan).strip()].append(idx)
    for uan, idxs in uan_to_idxs.items():
        for other in idxs[1:]:
            union(idxs[0], other)

    # Link by 10-char PAN
    pan_to_idxs = defaultdict(list)
    for idx, r in enumerate(all_history_records):
        pan = r.get('pan')
        if pan and len(str(pan).strip()) == 10:
            pan_to_idxs[str(pan).strip().upper()].append(idx)
    for pan, idxs in pan_to_idxs.items():
        for other in idxs[1:]:
            union(idxs[0], other)

    # Link by 12-digit Aadhaar
    aadhaar_to_idxs = defaultdict(list)
    for idx, r in enumerate(all_history_records):
        aadhaar = r.get('aadhaar')
        if aadhaar and len(str(aadhaar).strip()) == 12:
            aadhaar_to_idxs[str(aadhaar).strip()].append(idx)
    for aadhaar, idxs in aadhaar_to_idxs.items():
        for other in idxs[1:]:
            union(idxs[0], other)

    # Link by Normalized Name when there are NO conflicting valid statutory IDs
    norm_to_idxs = defaultdict(list)
    for idx, r in enumerate(all_history_records):
        norm = r.get('norm_name')
        if norm:
            norm_to_idxs[norm].append(idx)

    for norm, idxs in norm_to_idxs.items():
        valid_uans = set(all_history_records[i]['uan'] for i in idxs if all_history_records[i].get('uan') and len(str(all_history_records[i]['uan']).strip()) == 12)
        valid_pans = set(all_history_records[i]['pan'] for i in idxs if all_history_records[i].get('pan') and len(str(all_history_records[i]['pan']).strip()) == 10)
        
        # If no conflicting UANs and no conflicting PANs, union all rows for this normalized name
        if len(valid_uans) <= 1 and len(valid_pans) <= 1:
            first = idxs[0]
            for other in idxs[1:]:
                union(first, other)

    # Group all records by their final cluster root
    final_clusters = defaultdict(list)
    for idx, r in enumerate(all_history_records):
        root = find(idx)
        final_clusters[root].append(r)

    # Compile member records
    unique_member_rows = []
    for root, records in final_clusters.items():
        all_names = [r['emp_name'] for r in records if r.get('emp_name')]
        all_norm_names = [r['norm_name'] for r in records if r.get('norm_name')]
        all_emp_ids = [r['emp_id'] for r in records if r.get('emp_id')]
        all_uans = [r['uan'] for r in records if r.get('uan') and len(str(r['uan']).strip()) == 12]
        all_pans = [r['pan'] for r in records if r.get('pan') and len(str(r['pan']).strip()) == 10]
        all_aadhaars = [r['aadhaar'] for r in records if r.get('aadhaar') and len(str(r['aadhaar']).strip()) == 12]
        all_esi = [r['esi_number'] for r in records if r.get('esi_number')]

        best_name = sorted(all_names, key=lambda x: len(x), reverse=True)[0] if all_names else 'UNKNOWN'
        best_norm = all_norm_names[0] if all_norm_names else clean_name(best_name)[1]
        best_emp_id = all_emp_ids[0] if all_emp_ids else None
        best_uan = all_uans[0] if all_uans else None
        best_pan = all_pans[0] if all_pans else None
        best_aadhaar = all_aadhaars[0] if all_aadhaars else None
        best_esi = all_esi[0] if all_esi else None

        # Determine stable canonical cluster key
        if best_uan:
            cluster_key = f"UAN:{best_uan}"
        elif best_pan:
            cluster_key = f"PAN:{best_pan}"
        elif best_aadhaar:
            cluster_key = f"AADHAAR:{best_aadhaar}"
        else:
            cluster_key = f"NAME:{best_norm}"

        # Collect dates
        valid_dojs = sorted([r['doj'] for r in records if r.get('doj') and str(r['doj'])[:4].isdigit() and int(str(r['doj'])[:4]) > 1990])
        earliest_doj = valid_dojs[0] if valid_dojs else None

        valid_exits = sorted([r['exit_date'] for r in records if r.get('exit_date') and str(r['exit_date'])[:4].isdigit() and int(str(r['exit_date'])[:4]) > 1990])
        confirmed_exit_date = valid_exits[-1] if valid_exits else None

        # Periods
        periods = []
        for r in records:
            if r.get('period_year') and r.get('period_month'):
                periods.append((int(r['period_year']), int(r['period_month'])))

        if periods:
            sorted_periods = sorted(periods)
            first_year, first_month = sorted_periods[0]
            first_period = f"{first_year}-{str(first_month).zfill(2)}"
            latest_year, latest_month = sorted_periods[-1]
            latest_period = f"{latest_year}-{str(latest_month).zfill(2)}"
        else:
            first_period = None
            latest_period = None

        # Addresses
        perm_addrs = sorted([r['permanent_address'] for r in records if r.get('permanent_address')], key=lambda x: len(x), reverse=True)
        best_perm_address = perm_addrs[0] if perm_addrs else None

        temp_addrs = sorted([r['temporary_address'] for r in records if r.get('temporary_address')], key=lambda x: len(x), reverse=True)
        best_temp_address = temp_addrs[0] if temp_addrs else None

        all_addrs = perm_addrs + temp_addrs
        best_address = all_addrs[0] if all_addrs else None

        # Banking
        bank_accs = [r['bank_account'] for r in records if r.get('bank_account')]
        bank_ifscs = [r['bank_ifsc'] for r in records if r.get('bank_ifsc')]
        bank_names = [r['bank_name'] for r in records if r.get('bank_name')]
        bank_acc = bank_accs[0] if bank_accs else None
        bank_ifsc = bank_ifscs[0] if bank_ifscs else None
        bank_name = bank_names[0] if bank_names else None

        # Demographics
        father_names = [r['father_name'] for r in records if r.get('father_name')]
        dobs = [r['dob'] for r in records if r.get('dob')]
        genders = [r['gender'] for r in records if r.get('gender')]
        marital_statuses = [r['marital_status'] for r in records if r.get('marital_status')]
        blood_groups = [r['blood_group'] for r in records if r.get('blood_group')]
        mobiles = [r['mobile'] for r in records if r.get('mobile')]

        father_name = father_names[0] if father_names else None
        dob = dobs[0] if dobs else None
        gender = genders[0] if genders else None
        marital_status = marital_statuses[0] if marital_statuses else None
        blood_group = blood_groups[0] if blood_groups else None
        mobile = mobiles[0] if mobiles else None

        # Compensation
        salaries = []
        for r in records:
            if r.get('gross_salary') or r.get('basic') or r.get('net_salary') or r.get('pf_deduction'):
                py = int(r['period_year']) if r.get('period_year') else 0
                pm = int(r['period_month']) if r.get('period_month') else 0
                salaries.append((
                    (py, pm),
                    r.get('gross_salary'),
                    r.get('basic'),
                    r.get('net_salary'),
                    r.get('pf_deduction')
                ))

        last_gross, last_basic, last_net, last_pf_ded = None, None, None, None
        if salaries:
            sorted_salaries = sorted(salaries, key=lambda s: s[0], reverse=True)
            for s in sorted_salaries:
                if s[1] is not None and last_gross is None:
                    last_gross = s[1]
                if s[2] is not None and last_basic is None:
                    last_basic = s[2]
                if s[3] is not None and last_net is None:
                    last_net = s[3]
                if s[4] is not None and last_pf_ded is None:
                    last_pf_ded = s[4]
                if all(v is not None for v in [last_gross, last_basic, last_net, last_pf_ded]):
                    break

        unique_member_rows.append({
            'cluster_key': cluster_key,
            'emp_name': best_name,
            'norm_name': best_norm,
            'emp_id': best_emp_id,
            'uan': best_uan,
            'pan': best_pan,
            'aadhaar': best_aadhaar,
            'esi_number': best_esi,
            'earliest_pf_doj': earliest_doj,
            'confirmed_exit_date': confirmed_exit_date,
            'first_pf_period': first_period,
            'latest_pf_period': latest_period,
            'total_pf_appearances': len(records),
            'address': best_address,
            'permanent_address': best_perm_address,
            'temporary_address': best_temp_address,
            'bank_name': bank_name,
            'bank_account': bank_acc,
            'bank_ifsc': bank_ifsc,
            'father_name': father_name,
            'dob': dob,
            'gender': gender,
            'marital_status': marital_status,
            'blood_group': blood_group,
            'mobile': mobile,
            'last_drawn_gross': last_gross,
            'last_drawn_basic': last_basic,
            'last_drawn_net': last_net,
            'last_pf_deduction': last_pf_ded
        })

    df_unique = pd.DataFrame(unique_member_rows)
    cursor.execute("DROP TABLE IF EXISTS refine_pf_unique_members")
    df_unique.to_sql('refine_pf_unique_members', conn, if_exists='replace', index=False)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_uniq_norm_name ON refine_pf_unique_members(norm_name)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_uniq_pan ON refine_pf_unique_members(pan)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_uniq_uan ON refine_pf_unique_members(uan)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_uniq_aadhaar ON refine_pf_unique_members(aadhaar)")

    conn.commit()
    conn.close()

    print(f"\n[SUCCESS] refine_pf_unique_members created with {len(df_unique)} unique member profiles!")
    print("=" * 60)

    # 4. Integrate embedded monthly exits directly
    try:
        from extract_pf_embedded_exits import extract_embedded_exits
        extract_embedded_exits()
    except Exception as e:
        print(f"[WARN] Could not automatically run extract_embedded_exits: {e}")

    # 5. Enrich missing UAN/PAN/Aadhaar from Master (multi-anchor confirmed only)
    try:
        from enrich_pf_from_master import enrich_pf_from_master
        enrich_pf_from_master()
    except Exception as e:
        print(f"[WARN] Could not automatically run enrich_pf_from_master: {e}")

if __name__ == '__main__':
    main()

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
    # If Excel serial number or string
    try:
        dt = pd.to_datetime(s, errors='coerce', dayfirst=False)
        if pd.isna(dt):
            dt = pd.to_datetime(s, errors='coerce', dayfirst=True)
        if not pd.isna(dt):
            return dt.strftime('%Y-%m-%d')
    except Exception:
        pass
    if len(s) >= 10 and (s[4] == '-' or s[2] == '-'):
        return s[:10]
    return s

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

        # Fetch all raw rows
        try:
            raw_data = pd.read_sql_query(f"SELECT * FROM {raw_table}", conn)
        except Exception as e:
            print(f"  [ERROR] Reading {raw_table}: {e}")
            continue

        refined_rows = []
        for _, row in raw_data.iterrows():
            r = row.to_dict()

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

    # 3. Build refine_pf_unique_members
    print("\nBuilding deduplicated 'refine_pf_unique_members'...")
    
    # We group by primary canonical identity:
    # Build unique individual clusters from all_history_records
    members = {}

    for r in all_history_records:
        norm = r['norm_name']
        pan = r['pan']
        uan = r['uan']
        aadhaar = r['aadhaar']

        # Determine key
        if pan:
            key = f"PAN:{pan}"
        elif uan:
            key = f"UAN:{uan}"
        elif aadhaar:
            key = f"AADHAAR:{aadhaar}"
        elif norm:
            key = f"NAME:{norm}"
        else:
            continue

        if key not in members:
            members[key] = {
                'cluster_key': key,
                'emp_name': r['emp_name'],
                'norm_name': norm,
                'emp_id': r['emp_id'],
                'uan': uan,
                'pan': pan,
                'aadhaar': aadhaar,
                'esi_numbers': set(),
                'all_dojs': set(),
                'all_exit_dates': set(),
                'periods': [],
                'sheet_categories': set(),
                'perm_addresses': set(),
                'temp_addresses': set(),
                'all_addresses': set(),
                'bank_accounts': set(),
                'bank_ifscs': set(),
                'bank_names': set(),
                'father_names': set(),
                'dobs': set(),
                'genders': set(),
                'marital_statuses': set(),
                'blood_groups': set(),
                'mobiles': set(),
                'salaries': [],
                'total_appearances': 0
            }

        m = members[key]
        m['total_appearances'] += 1

        # Fallbacks for identifiers (strictly derived from PF records)
        if not m['emp_name'] and r['emp_name']:
            m['emp_name'] = r['emp_name']
        if not m['norm_name'] and norm:
            m['norm_name'] = norm
        if not m['emp_id'] and r['emp_id']:
            m['emp_id'] = r['emp_id']
        if not m['uan'] and uan:
            m['uan'] = uan
        if not m['pan'] and pan:
            m['pan'] = pan
        if not m['aadhaar'] and aadhaar:
            m['aadhaar'] = aadhaar
        if r['esi_number']:
            m['esi_numbers'].add(r['esi_number'])

        if r['doj']:
            m['all_dojs'].add(r['doj'])
        if r['exit_date']:
            m['all_exit_dates'].add(r['exit_date'])
        if r['period_year'] and r['period_month']:
            m['periods'].append((int(r['period_year']), int(r['period_month'])))
        if r['sheet_category']:
            m['sheet_categories'].add(r['sheet_category'])
        if r['permanent_address']:
            m['perm_addresses'].add(r['permanent_address'])
            m['all_addresses'].add(r['permanent_address'])
        if r['temporary_address']:
            m['temp_addresses'].add(r['temporary_address'])
            m['all_addresses'].add(r['temporary_address'])
        if r['bank_account']:
            m['bank_accounts'].add(r['bank_account'])
        if r['bank_ifsc']:
            m['bank_ifscs'].add(r['bank_ifsc'])
        if r['bank_name']:
            m['bank_names'].add(r['bank_name'])
        if r['father_name']:
            m['father_names'].add(r['father_name'])
        if r['dob']:
            m['dobs'].add(r['dob'])
        if r['gender']:
            m['genders'].add(r['gender'])
        if r['marital_status']:
            m['marital_statuses'].add(r['marital_status'])
        if r['blood_group']:
            m['blood_groups'].add(r['blood_group'])
        if r['mobile']:
            m['mobiles'].add(r['mobile'])

        # Capture compensation figures with period tag
        if r['gross_salary'] or r['basic'] or r['net_salary'] or r['pf_deduction']:
            py = int(r['period_year']) if r['period_year'] else 0
            pm = int(r['period_month']) if r['period_month'] else 0
            m['salaries'].append((
                (py, pm),
                r['gross_salary'],
                r['basic'],
                r['net_salary'],
                r['pf_deduction']
            ))

    # Compile member records
    unique_member_rows = []
    for key, m in members.items():
        # Earliest DOJ
        valid_dojs = sorted([d for d in m['all_dojs'] if d and d[:4].isdigit() and int(d[:4]) > 1990])
        earliest_doj = valid_dojs[0] if valid_dojs else None

        # Exit date
        valid_exits = sorted([d for d in m['all_exit_dates'] if d and d[:4].isdigit() and int(d[:4]) > 1990])
        confirmed_exit_date = valid_exits[-1] if valid_exits else None

        # Periods: first and latest
        if m['periods']:
            sorted_periods = sorted(m['periods'])
            first_year, first_month = sorted_periods[0]
            first_period = f"{first_year}-{str(first_month).zfill(2)}"
            latest_year, latest_month = sorted_periods[-1]
            latest_period = f"{latest_year}-{str(latest_month).zfill(2)}"
        else:
            first_period = None
            latest_period = None

        # Status
        if confirmed_exit_date or 'EXIT_REGISTER' in m['sheet_categories']:
            emp_status = 'EXITED'
        else:
            emp_status = 'ACTIVE_IN_PF'

        # Longest permanent, temporary, and fallback address
        sorted_perm = sorted(list(m['perm_addresses']), key=lambda x: len(x), reverse=True)
        best_perm_address = sorted_perm[0] if sorted_perm else None

        sorted_temp = sorted(list(m['temp_addresses']), key=lambda x: len(x), reverse=True)
        best_temp_address = sorted_temp[0] if sorted_temp else None

        sorted_all = sorted(list(m['all_addresses']), key=lambda x: len(x), reverse=True)
        best_address = sorted_all[0] if sorted_all else None

        bank_acc = list(m['bank_accounts'])[0] if m['bank_accounts'] else None
        bank_ifsc = list(m['bank_ifscs'])[0] if m['bank_ifscs'] else None
        bank_name = list(m['bank_names'])[0] if m['bank_names'] else None
        father_name = list(m['father_names'])[0] if m['father_names'] else None
        dob = list(m['dobs'])[0] if m['dobs'] else None
        gender = list(m['genders'])[0] if m['genders'] else None
        marital_status = list(m['marital_statuses'])[0] if m['marital_statuses'] else None
        blood_group = list(m['blood_groups'])[0] if m['blood_groups'] else None
        mobile = list(m['mobiles'])[0] if m['mobiles'] else None
        esi_no = list(m['esi_numbers'])[0] if m['esi_numbers'] else None

        # Last drawn compensation from latest available PF payroll record
        last_gross, last_basic, last_net, last_pf_ded = None, None, None, None
        if m['salaries']:
            sorted_salaries = sorted(m['salaries'], key=lambda s: s[0], reverse=True)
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
            'cluster_key': m['cluster_key'],
            'emp_name': m['emp_name'],
            'norm_name': m['norm_name'],
            'emp_id': m['emp_id'],
            'uan': m['uan'],
            'pan': m['pan'],
            'aadhaar': m['aadhaar'],
            'esi_number': esi_no,
            'earliest_pf_doj': earliest_doj,
            'confirmed_exit_date': confirmed_exit_date,
            'employment_status': emp_status,
            'first_pf_period': first_period,
            'latest_pf_period': latest_period,
            'total_pf_appearances': m['total_appearances'],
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

if __name__ == '__main__':
    main()

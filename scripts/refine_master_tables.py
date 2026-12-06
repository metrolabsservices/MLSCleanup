"""
scripts/refine_master_tables.py
===============================
Metrolabs Employee Data Cleanup Engine: Master Tracker Standardization & Deduplication
Pure Master-only refinement (reads strictly from raw_master_employees & raw_master_interns):
  1. refine_master_employees        (722 cleaned employee rows)
  2. refine_master_interns          (39 cleaned intern rows)
  3. refine_master_unique_employees (deduplicated golden Master profiles via Union-Find:
                                     UAN -> PAN -> Aadhaar -> emp_id -> norm_name)
"""

import re
import sqlite3
from collections import defaultdict
import pandas as pd

DB_PATH = 'docs/mls_employees.db'

JUNK_STRS = {
    'none', 'nan', 'null', '-', '--', 'n/a', 'na', 'not provided',
    'notprovided', 'nil', '#n/a', 'not available', 'new employee', 'new'
}


def clean_str(val):
    if val is None or pd.isna(val):
        return None
    s = str(val).strip()
    if not s or s.lower() in JUNK_STRS:
        return None
    return re.sub(r'\s+', ' ', s)


def clean_name(val):
    s = clean_str(val)
    if not s:
        return None, None
    title_name = s.title()
    norm = re.sub(r'[^A-Za-z0-9 ]', ' ', s.upper())
    norm = re.sub(r'\s+', ' ', norm).strip()
    return title_name, norm


def digits_only(val):
    s = clean_str(val)
    if not s:
        return None
    if s.endswith('.0'):
        s = s[:-2]
    d = ''.join(c for c in s if c.isdigit())
    return d if d else None


def clean_uan(val):
    d = digits_only(val)
    return d if d and len(d) == 12 else None


def clean_pan(val):
    s = clean_str(val)
    if not s:
        return None
    s = re.sub(r'\s+', '', s.upper())
    return s if re.match(r'^[A-Z]{5}[0-9]{4}[A-Z]$', s) else None


def clean_aadhaar(val):
    d = digits_only(val)
    return d if d and len(d) == 12 else None


def clean_ifsc(val):
    s = clean_str(val)
    if not s:
        return None
    s = re.sub(r'\s+', '', s.upper())
    return s if re.match(r'^[A-Z]{4}0[A-Z0-9]{6}$', s) else None


def clean_mobile(val):
    d = digits_only(val)
    if not d or len(d) < 10:
        return None
    return d[-10:]


def clean_emp_id(val):
    s = clean_str(val)
    if not s:
        return None
    s_up = re.sub(r'\s+', '', s.upper())
    if s_up in ('NA', 'NIL', 'NONE', 'NEW', 'NEWEMPLOYEE', '-'):
        return None
    return s_up


def clean_date(val):
    s = clean_str(val)
    if not s:
        return None
    s_lower = s.lower()
    if any(k in s_lower for k in ['continu', 'working', 'active', 'present', 'running', 'payroll', 'current']):
        return None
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
    return None


def clean_number(val):
    s = clean_str(val)
    if not s:
        return None
    s = s.replace(',', '').replace('₹', '').replace('Rs.', '').replace('Rs', '').strip()
    try:
        return round(float(s), 2)
    except Exception:
        return None


def first_non_empty(values):
    for v in values:
        if v is not None and str(v).strip() != '':
            return v
    return None


def main():
    print("=" * 65)
    print("  MASTER TRACKER STANDARDIZATION & DEDUPLICATION (PURE MASTER)")
    print("=" * 65)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # 1. Refine raw_master_employees
    raw_emp = pd.read_sql_query("SELECT * FROM raw_master_employees ORDER BY excel_row_num", conn)
    emp_rows = []
    for _, row in raw_emp.iterrows():
        r = row.to_dict()
        emp_name, norm_name = clean_name(r.get('Name'))
        if not emp_name or norm_name in ('NAME', 'EMPLOYEE NAME', 'NAME OF THE EMPLOYEE'):
            continue

        emp_rows.append({
            'excel_row_num': int(r.get('excel_row_num') or 0),
            'employee_type': clean_str(r.get('Employee Type')),
            'emp_id': clean_emp_id(r.get('Employee. ID')),
            'contract_emp_id': clean_emp_id(r.get('Contract Employee ID')),
            'emp_name': emp_name,
            'norm_name': norm_name,
            'uan': clean_uan(r.get('UAN.NO')),
            'pan': clean_pan(r.get('Pan Card')),
            'aadhaar': clean_aadhaar(r.get('Aadhar Number')),
            'esi_number': clean_str(r.get('ESIC.NO')),
            'pf_doj': clean_date(r.get('DATE OF JOINING (PF)')),
            'actual_doj': clean_date(r.get('Actual DOJ')),
            'document_doj': clean_date(r.get('Document DOJ')),
            'exit_date': clean_date(r.get('LWD/ Date of Exit')),
            'designation': clean_str(r.get('Designation')),
            'email': clean_str(r.get('Email')),
            'father_name': clean_str(r.get('Father Name')),
            'mother_name': clean_str(r.get('Mother Name')),
            'dob': clean_date(r.get('Date of Birth')),
            'gender': clean_str(r.get('GENDER')),
            'marital_status': clean_str(r.get('MARITAL STATUS')),
            'blood_group': clean_str(r.get('Blood Group')),
            'mobile': clean_mobile(r.get('Contact Number')),
            'mobile_2': clean_mobile(r.get('Contact Number 2')),
            'permanent_address': clean_str(r.get('Permanent Address')),
            'temporary_address': clean_str(r.get('Temporary Address')),
            'bank_name': clean_str(r.get('Bank Name')),
            'bank_account': digits_only(r.get('Bank Account Number')),
            'bank_ifsc': clean_ifsc(r.get('IFSC Code')),
            'joining_ctc': clean_number(r.get('Joining CTC')),
            'actual_gross': clean_number(r.get('Actual Gross')),
            'net_take_home': clean_number(r.get('Net Take Home')),
            'remarks': clean_str(r.get('Remarks')),
        })

    df_emp = pd.DataFrame(emp_rows)
    cur.execute("DROP TABLE IF EXISTS refine_master_employees")
    df_emp.to_sql('refine_master_employees', conn, if_exists='replace', index=False)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_rm_emp_norm ON refine_master_employees(norm_name)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_rm_emp_id ON refine_master_employees(emp_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_rm_emp_pan ON refine_master_employees(pan)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_rm_emp_uan ON refine_master_employees(uan)")
    print(f"  [OK] refine_master_employees created with {len(df_emp)} rows.")

    # 2. Refine raw_master_interns
    raw_int = pd.read_sql_query("SELECT * FROM raw_master_interns ORDER BY excel_row_num", conn)
    int_rows = []
    for _, row in raw_int.iterrows():
        r = row.to_dict()
        emp_name, norm_name = clean_name(r.get('Name of the employee'))
        if not emp_name or norm_name in ('NAME', 'NAME OF THE EMPLOYEE'):
            continue

        int_rows.append({
            'excel_row_num': int(r.get('excel_row_num') or 0),
            'emp_id': clean_emp_id(r.get('Emp Id')),
            'emp_name': emp_name,
            'norm_name': norm_name,
            'doj': clean_date(r.get('Date of joining')),
            'exit_date': clean_date(r.get('Date of Exit')),
            'designation': clean_str(r.get('Designation')),
            'email': clean_str(r.get('EMAIL.ID')),
            'mobile': clean_mobile(r.get('Contact num1')),
            'mobile_2': clean_mobile(r.get('Contact Num2')),
            'pan': clean_pan(r.get('Pan card')),
            'aadhaar': clean_aadhaar(r.get('Aadhar card')),
            'bank_account': digits_only(r.get('Bank account number')),
            'bank_name': clean_str(r.get('Bank Name')),
            'bank_ifsc': clean_ifsc(r.get('IFSC Code')),
            'take_home_salary': clean_number(r.get('Take Home Salary')),
            'ctc': clean_number(r.get('CTC')),
            'blood_group': clean_str(r.get('Blood Group')),
            'permanent_address': clean_str(r.get('Permanent Address')),
            'temporary_address': clean_str(r.get('Temporary address')),
        })

    df_int = pd.DataFrame(int_rows)
    cur.execute("DROP TABLE IF EXISTS refine_master_interns")
    df_int.to_sql('refine_master_interns', conn, if_exists='replace', index=False)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_rm_int_norm ON refine_master_interns(norm_name)")
    print(f"  [OK] refine_master_interns created with {len(df_int)} rows.")

    # 3. Build refine_master_unique_employees via Union-Find:
    #    UAN -> PAN -> Aadhaar -> emp_id -> norm_name (when no conflicting IDs)
    n_rows = len(emp_rows)
    parent = list(range(n_rows))

    def find(i):
        path = []
        while parent[i] != i:
            path.append(i)
            i = parent[i]
        for node in path:
            parent[node] = i
        return i

    def union(i, j):
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[ri] = rj

    def union_by_key(key_fn):
        groups = defaultdict(list)
        for idx, r in enumerate(emp_rows):
            val = key_fn(r)
            if val:
                groups[val].append(idx)
        for idxs in groups.values():
            for other in idxs[1:]:
                union(idxs[0], other)

    # Passes 1-4: Statutory & Employee IDs
    union_by_key(lambda r: r['uan'])
    union_by_key(lambda r: r['pan'])
    union_by_key(lambda r: r['aadhaar'])
    union_by_key(lambda r: r['emp_id'])

    # Pass 5: Normalized Name when no conflicting UAN, PAN, Aadhaar, or emp_id
    norm_groups = defaultdict(list)
    for idx, r in enumerate(emp_rows):
        if r['norm_name']:
            norm_groups[r['norm_name']].append(idx)

    for idxs in norm_groups.values():
        uans = {emp_rows[i]['uan'] for i in idxs if emp_rows[i]['uan']}
        pans = {emp_rows[i]['pan'] for i in idxs if emp_rows[i]['pan']}
        aads = {emp_rows[i]['aadhaar'] for i in idxs if emp_rows[i]['aadhaar']}
        eids = {emp_rows[i]['emp_id'] for i in idxs if emp_rows[i]['emp_id']}
        if len(uans) <= 1 and len(pans) <= 1 and len(aads) <= 1 and len(eids) <= 1:
            for other in idxs[1:]:
                union(idxs[0], other)

    clusters = defaultdict(list)
    for idx, r in enumerate(emp_rows):
        clusters[find(idx)].append(r)

    unique_rows = []
    for _, recs in clusters.items():
        # Order chronologically by excel_row_num so latest row wins for current designation/exit
        recs_sorted = sorted(recs, key=lambda x: x['excel_row_num'])
        recs_rev = list(reversed(recs_sorted))

        best_name = sorted([r['emp_name'] for r in recs if r['emp_name']], key=len, reverse=True)[0]
        best_norm = recs_sorted[0]['norm_name']
        best_uan = first_non_empty(r['uan'] for r in recs_rev)
        best_pan = first_non_empty(r['pan'] for r in recs_rev)
        best_aad = first_non_empty(r['aadhaar'] for r in recs_rev)
        best_emp_id = first_non_empty(r['emp_id'] for r in recs_rev)
        best_contract_id = first_non_empty(r['contract_emp_id'] for r in recs_rev)

        if best_uan:
            ckey = f"UAN:{best_uan}"
        elif best_pan:
            ckey = f"PAN:{best_pan}"
        elif best_aad:
            ckey = f"AADHAAR:{best_aad}"
        elif best_emp_id:
            ckey = f"EMPID:{best_emp_id}"
        else:
            ckey = f"NAME:{best_norm}"

        all_dojs = sorted([
            d for r in recs_sorted for d in (r['actual_doj'], r['pf_doj'], r['document_doj']) if d
        ])
        all_exits = sorted([r['exit_date'] for r in recs_sorted if r['exit_date']])

        perm_addr = first_non_empty(r['permanent_address'] for r in recs_rev)
        temp_addr = first_non_empty(r['temporary_address'] for r in recs_rev)

        unique_rows.append({
            'cluster_key': ckey,
            'emp_name': best_name,
            'norm_name': best_norm,
            'emp_id': best_emp_id,
            'contract_emp_id': best_contract_id,
            'employee_type': first_non_empty(r['employee_type'] for r in recs_rev),
            'uan': best_uan,
            'pan': best_pan,
            'aadhaar': best_aad,
            'esi_number': first_non_empty(r['esi_number'] for r in recs_rev),
            'earliest_doj': all_dojs[0] if all_dojs else None,
            'pf_doj': first_non_empty(r['pf_doj'] for r in recs_sorted),
            'actual_doj': first_non_empty(r['actual_doj'] for r in recs_sorted),
            'confirmed_exit_date': all_exits[-1] if all_exits else None,
            'occurrence_count': len(recs_sorted),
            'excel_rows': ', '.join(str(r['excel_row_num']) for r in recs_sorted),
            'designation': first_non_empty(r['designation'] for r in recs_rev),
            'email': first_non_empty(r['email'] for r in recs_rev),
            'mobile': first_non_empty(r['mobile'] for r in recs_rev),
            'mobile_2': first_non_empty(r['mobile_2'] for r in recs_rev),
            'father_name': first_non_empty(r['father_name'] for r in recs_rev),
            'mother_name': first_non_empty(r['mother_name'] for r in recs_rev),
            'dob': first_non_empty(r['dob'] for r in recs_rev),
            'gender': first_non_empty(r['gender'] for r in recs_rev),
            'marital_status': first_non_empty(r['marital_status'] for r in recs_rev),
            'blood_group': first_non_empty(r['blood_group'] for r in recs_rev),
            'address': perm_addr or temp_addr,
            'permanent_address': perm_addr,
            'temporary_address': temp_addr,
            'bank_name': first_non_empty(r['bank_name'] for r in recs_rev),
            'bank_account': first_non_empty(r['bank_account'] for r in recs_rev),
            'bank_ifsc': first_non_empty(r['bank_ifsc'] for r in recs_rev),
            'joining_ctc': first_non_empty(r['joining_ctc'] for r in recs_sorted),
            'actual_gross': first_non_empty(r['actual_gross'] for r in recs_rev),
            'net_take_home': first_non_empty(r['net_take_home'] for r in recs_rev),
        })

    df_uniq = pd.DataFrame(unique_rows)
    cur.execute("DROP TABLE IF EXISTS refine_master_unique_employees")
    df_uniq.to_sql('refine_master_unique_employees', conn, if_exists='replace', index=False)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_rm_uniq_norm ON refine_master_unique_employees(norm_name)")
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_rm_uniq_emp_id ON refine_master_unique_employees(emp_id)")
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_rm_uniq_uan ON refine_master_unique_employees(uan)")
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_rm_uniq_pan ON refine_master_unique_employees(pan)")
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_rm_uniq_aadhaar ON refine_master_unique_employees(aadhaar)")

    conn.commit()
    conn.close()

    print(f"  [OK] refine_master_unique_employees created with {len(df_uniq)} unique Master profiles!")
    print(f"       - With UAN     : {df_uniq['uan'].notna().sum()}")
    print(f"       - With PAN     : {df_uniq['pan'].notna().sum()}")
    print(f"       - With Aadhaar : {df_uniq['aadhaar'].notna().sum()}")
    print(f"       - With Emp ID  : {df_uniq['emp_id'].notna().sum()}")
    print(f"       - Exited       : {df_uniq['confirmed_exit_date'].notna().sum()}")
    print(f"       - Active       : {df_uniq['confirmed_exit_date'].isna().sum()}")
    print("=" * 65)

    try:
        from enrich_master_from_pf import enrich_master_from_pf
        enrich_master_from_pf()
    except Exception as e:
        print(f"[WARN] Could not automatically run enrich_master_from_pf: {e}")

    try:
        from enrich_master_from_docs import enrich_master_from_docs
        enrich_master_from_docs()
    except Exception as e:
        print(f"[WARN] Could not automatically run enrich_master_from_docs: {e}")

    try:
        from enrich_bank_from_xls import enrich_bank_from_xls
        enrich_bank_from_xls()
    except Exception as e:
        print(f"[WARN] Could not automatically run enrich_bank_from_xls: {e}")


if __name__ == '__main__':
    main()

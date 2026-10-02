import pandas as pd
import numpy as np

excel_path = r'e:\Metrolabs\repos\MLSCleanup\data\input\Master DATABASE 2026 from Starting.xlsx'
df = pd.read_excel(excel_path, sheet_name='Employees')

def is_valid_val(val):
    if pd.isna(val):
        return False
    s = str(val).strip()
    if s == '' or s.lower() in ['nan', 'none', 'nat', '-', 'na', 'n/a', '0', 'not provided', 'null', 'nil']:
        return False
    return True

# Filter rows that have at least one identifying field (Name, Emp ID, or Contact Number)
has_any_id = df.apply(lambda r: is_valid_val(r['Name']) or is_valid_val(r['Employee. ID']) or is_valid_val(r['Contact Number']), axis=1)
active_df = df[has_any_id].copy()

total_rows = len(df)
valid_rows = len(active_df)

print(f"Total raw rows: {total_rows}")
print(f"Rows with actual employee data (Name / ID / Phone): {valid_rows}")
print(f"Completely blank / empty rows: {total_rows - valid_rows}")

cols_to_audit = [
    ('Employee. ID', 'Employee Code / ID'),
    ('Name', 'Full Name'),
    ('Contact Number', 'Mobile Number'),
    ('Email', 'Email ID'),
    ('Pan Card', 'PAN Card'),
    ('Aadhar Number', 'Aadhaar Number'),
    ('Permanent Address', 'Permanent Address'),
    ('Temporary Address', 'Temporary / Current Address'),
    ('Bank Account Number', 'Bank Account Number'),
    ('IFSC Code', 'IFSC Code'),
    ('Bank Name', 'Bank Name'),
    ('UAN.NO', 'UAN (PF Number)'),
    ('ESIC.NO', 'ESIC Number'),
    ('DATE OF JOINING (PF)', 'PF Date of Joining'),
    ('Actual DOJ', 'Actual Date of Joining'),
    ('Date of Birth', 'Date of Birth'),
    ('GENDER', 'Gender'),
    ('Father Name', 'Father / Spouse Name'),
    ('Designation', 'Designation')
]

print("\n" + "="*85)
print(f"{'FIELD NAME':<30} | {'PRESENT':<8} | {'% COMPLETE':<12} | {'MISSING':<8}")
print("="*85)

audit_results = []
for col, label in cols_to_audit:
    valid_mask = active_df[col].apply(is_valid_val)
    present_cnt = int(valid_mask.sum())
    missing_cnt = valid_rows - present_cnt
    pct = (present_cnt / valid_rows) * 100
    print(f"{label:<30} | {present_cnt:<8} | {pct:>10.1f}% | {missing_cnt:<8}")
    audit_results.append({
        'col': col,
        'label': label,
        'present': present_cnt,
        'missing': missing_cnt,
        'pct': round(pct, 1)
    })
print("="*85)

# Address analysis: Perm or Temp address
has_perm = active_df['Permanent Address'].apply(is_valid_val)
has_temp = active_df['Temporary Address'].apply(is_valid_val)
has_either_addr = has_perm | has_temp
missing_any_addr = (~has_either_addr).sum()

# PAN
has_pan = active_df['Pan Card'].apply(is_valid_val)
missing_pan = (~has_pan).sum()

# Both missing
missing_both = ((~has_either_addr) & (~has_pan)).sum()

# Bank
has_bank = active_df['Bank Account Number'].apply(is_valid_val) & active_df['IFSC Code'].apply(is_valid_val)
missing_bank = (~has_bank).sum()

# UAN
has_uan = active_df['UAN.NO'].apply(is_valid_val)
missing_uan = (~has_uan).sum()

print("\n--- CRITICAL GAPS SUMMARY ---")
print(f"1. Missing ALL Address (Neither Permanent NOR Temporary): {missing_any_addr} ({missing_any_addr/valid_rows*100:.1f}%)")
print(f"2. Missing PAN Card: {missing_pan} ({missing_pan/valid_rows*100:.1f}%)")
print(f"3. Missing BOTH Address & PAN: {missing_both} ({missing_both/valid_rows*100:.1f}%)")
print(f"4. Missing Complete Bank Details (Acc + IFSC): {missing_bank} ({missing_bank/valid_rows*100:.1f}%)")
print(f"5. Missing UAN (PF number): {missing_uan} ({missing_uan/valid_rows*100:.1f}%)")

# Let's inspect duplicates
print("\n--- DUPLICATE ANALYSIS ---")
clean_names = active_df['Name'].dropna().apply(lambda x: str(x).strip().title() if is_valid_val(x) else '')
clean_names = clean_names[clean_names != '']
dup_name_counts = clean_names.value_counts()
top_dup_names = dup_name_counts[dup_name_counts > 1]
print(f"Unique names: {clean_names.nunique()} | Names appearing multiple times: {len(top_dup_names)} (total duplicate rows: {top_dup_names.sum()})")
print("Top duplicate names:")
for name, cnt in top_dup_names.head(8).items():
    print(f"  - {name}: {cnt} occurrences")

# Check duplicate PANs
valid_pans = active_df['Pan Card'].dropna().apply(lambda x: str(x).strip().upper() if is_valid_val(x) else '')
valid_pans = valid_pans[valid_pans != '']
dup_pans = valid_pans.value_counts()[valid_pans.value_counts() > 1]
print(f"\nUnique PANs: {valid_pans.nunique()} | PANs appearing multiple times: {len(dup_pans)}")
for p, cnt in dup_pans.items():
    print(f"  - PAN {p}: {cnt} times")

# Check duplicate Aadhaar
valid_adh = active_df['Aadhar Number'].dropna().apply(lambda x: str(x).replace(' ', '').strip() if is_valid_val(x) else '')
valid_adh = valid_adh[valid_adh != '']
dup_adh = valid_adh.value_counts()[valid_adh.value_counts() > 1]
print(f"\nUnique Aadhaar: {valid_adh.nunique()} | Aadhaar appearing multiple times: {len(dup_adh)}")
for a, cnt in dup_adh.head(5).items():
    print(f"  - Aadhaar {a}: {cnt} times")

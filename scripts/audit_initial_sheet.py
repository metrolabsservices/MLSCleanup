import pandas as pd
import json

excel_path = r'e:\Metrolabs\repos\MLSCleanup\data\input\Master DATABASE 2026 from Starting.xlsx'

xl = pd.ExcelFile(excel_path)
print("Available sheets:", xl.sheet_names)

df = pd.read_excel(excel_path, sheet_name='Employees')
print(f"Total rows in raw 'Employees' sheet: {len(df)}")

# Rows where at least Name or Employee ID is present
has_identity = df['Name'].notnull() | df['Employee. ID'].notnull()
valid = df[has_identity].copy()
print(f"Rows with Name or Emp ID: {len(valid)}")

# Let's inspect rows without Name
no_name = df[df['Name'].isnull() & df['Employee. ID'].notnull()]
print(f"Rows with Emp ID but missing Name: {len(no_name)}")

# Clean whitespace
for c in valid.columns:
    if valid[c].dtype == object:
        valid[c] = valid[c].astype(str).str.strip()

# Check duplicates on Employee ID
emp_id_clean = valid['Employee. ID'].replace({'nan': '', 'None': '', '-': ''})
valid_emp_ids = emp_id_clean[emp_id_clean != '']
dup_emp_ids = valid_emp_ids[valid_emp_ids.duplicated(keep=False)]
print(f"Total rows with Emp ID: {len(valid_emp_ids)} | Unique Emp IDs: {valid_emp_ids.nunique()} | Duplicate Emp ID rows: {len(dup_emp_ids)}")

# Key columns completeness
cols = [
    'Employee. ID', 'Name', 'DATE OF JOINING (PF)', 'Actual DOJ',
    'UAN.NO', 'ESIC.NO', 'Pan Card', 'Aadhar Number',
    'Bank Account Number', 'IFSC Code', 'Permanent Address',
    'Temporary Address', 'Date of Birth', 'Contact Number', 'Email',
    'Father Name', 'GENDER', 'Designation'
]

print("\n" + "="*70)
print(f"{'COLUMN':<25} | {'PRESENT':<8} | {'% PRESENT':<10} | {'MISSING':<8}")
print("="*70)

summary_stats = {}
for col in cols:
    if col in valid.columns:
        s = valid[col].astype(str).str.strip().replace({'nan': '', 'None': '', 'NAT': '', '-': '', 'NA': '', 'N/A': '', '0': ''})
        has_val = s != ''
        cnt = has_val.sum()
        pct = (cnt / len(valid)) * 100
        missing = len(valid) - cnt
        summary_stats[col] = {'present': int(cnt), 'missing': int(missing), 'pct': round(pct, 1)}
        print(f"{col:<25} | {cnt:<8} | {pct:>8.1f}%  | {missing:<8}")

print("="*70)

# Check specifically:
# 1. Who has NO Address (neither Permanent nor Temporary)
perm_clean = valid['Permanent Address'].astype(str).str.strip().replace({'nan': '', 'None': '', '-': '', 'NA': '', 'N/A': ''})
temp_clean = valid['Temporary Address'].astype(str).str.strip().replace({'nan': '', 'None': '', '-': '', 'NA': '', 'N/A': ''})
no_any_address = (perm_clean == '') & (temp_clean == '')
print(f"\nEmployees with NO address at all (neither Perm nor Temp): {no_any_address.sum()} / {len(valid)}")

# 2. Who has NO PAN
pan_clean = valid['Pan Card'].astype(str).str.strip().replace({'nan': '', 'None': '', '-': '', 'NA': '', 'N/A': ''})
no_pan = pan_clean == ''
print(f"Employees with NO PAN: {no_pan.sum()} / {len(valid)}")

# 3. Who has NO UAN
uan_clean = valid['UAN.NO'].astype(str).str.strip().replace({'nan': '', 'None': '', '-': '', 'NA': '', 'N/A': '', '0': ''})
no_uan = uan_clean == ''
print(f"Employees with NO UAN: {no_uan.sum()} / {len(valid)}")

# 4. Who has NO Aadhaar
aadhaar_clean = valid['Aadhar Number'].astype(str).str.strip().replace({'nan': '', 'None': '', '-': '', 'NA': '', 'N/A': '', '0': ''})
no_aadhaar = aadhaar_clean == ''
print(f"Employees with NO Aadhaar: {no_aadhaar.sum()} / {len(valid)}")

# 5. Who has NO Bank Account
bank_clean = valid['Bank Account Number'].astype(str).str.strip().replace({'nan': '', 'None': '', '-': '', 'NA': '', 'N/A': '', '0': ''})
no_bank = bank_clean == ''
print(f"Employees with NO Bank Details: {no_bank.sum()} / {len(valid)}")

# 6. Critical overlap: Missing BOTH PAN and Address
missing_pan_and_addr = no_pan & no_any_address
print(f"Employees missing BOTH PAN and Address: {missing_pan_and_addr.sum()} / {len(valid)}")

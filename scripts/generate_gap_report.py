import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

excel_path = r'e:\Metrolabs\repos\MLSCleanup\data\input\Master DATABASE 2026 from Starting.xlsx'
df = pd.read_excel(excel_path, sheet_name='Employees')

def clean_val(v):
    if pd.isna(v): return ''
    s = str(v).strip()
    if s.lower() in ['nan', 'none', 'nat', '-', 'na', 'n/a', '0', 'not provided', 'null', 'nil']: return ''
    return s

def is_valid(v):
    return clean_val(v) != ''

# Filter rows that have an actual employee name or contact
active_df = df[df['Name'].apply(is_valid)].copy()

active_df['Clean_Emp_ID'] = active_df['Employee. ID'].apply(clean_val)
active_df['Clean_Name'] = active_df['Name'].apply(clean_val)
active_df['Clean_Mobile'] = active_df['Contact Number'].apply(clean_val)
active_df['Clean_PAN'] = active_df['Pan Card'].apply(clean_val).str.upper()
active_df['Clean_Aadhaar'] = active_df['Aadhar Number'].apply(clean_val).str.replace(' ', '')
active_df['Clean_UAN'] = active_df['UAN.NO'].apply(clean_val)
active_df['Clean_Perm_Address'] = active_df['Permanent Address'].apply(clean_val)
active_df['Clean_Temp_Address'] = active_df['Temporary Address'].apply(clean_val)
active_df['Clean_Bank_Acc'] = active_df['Bank Account Number'].apply(clean_val)
active_df['Clean_Bank_IFSC'] = active_df['IFSC Code'].apply(clean_val)
active_df['Clean_DOB'] = active_df['Date of Birth'].apply(clean_val)
active_df['Clean_PF_DOJ'] = active_df['DATE OF JOINING (PF)'].apply(clean_val)

# Flags
active_df['Missing_Address'] = (~active_df['Clean_Perm_Address'].apply(is_valid)) & (~active_df['Clean_Temp_Address'].apply(is_valid))
active_df['Missing_PAN'] = ~active_df['Clean_PAN'].apply(is_valid)
active_df['Missing_Aadhaar'] = ~active_df['Clean_Aadhaar'].apply(is_valid)
active_df['Missing_Bank'] = (~active_df['Clean_Bank_Acc'].apply(is_valid)) | (~active_df['Clean_Bank_IFSC'].apply(is_valid))
active_df['Missing_UAN'] = ~active_df['Clean_UAN'].apply(is_valid)

output_path = r'e:\Metrolabs\repos\MLSCleanup\reports\Metrolabs_Employee_Data_Gaps_Audit.xlsx'
import os
os.makedirs(os.path.dirname(output_path), exist_ok=True)
with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
    # Sheet 1: Missing Address
    no_addr_df = active_df[active_df['Missing_Address']][['Clean_Emp_ID', 'Clean_Name', 'Clean_Mobile', 'Clean_PAN', 'Clean_Aadhaar', 'Clean_PF_DOJ', 'Designation']]
    no_addr_df.columns = ['Emp ID', 'Employee Name', 'Mobile', 'PAN Card', 'Aadhaar', 'PF DOJ', 'Designation']
    no_addr_df.to_excel(writer, sheet_name='Missing Address', index=False)

    # Sheet 2: Missing PAN
    no_pan_df = active_df[active_df['Missing_PAN']][['Clean_Emp_ID', 'Clean_Name', 'Clean_Mobile', 'Clean_Aadhaar', 'Clean_Perm_Address', 'Clean_PF_DOJ']]
    no_pan_df.columns = ['Emp ID', 'Employee Name', 'Mobile', 'Aadhaar', 'Permanent Address', 'PF DOJ']
    no_pan_df.to_excel(writer, sheet_name='Missing PAN', index=False)

    # Sheet 3: Missing Both PAN & Address
    no_both_df = active_df[active_df['Missing_Address'] & active_df['Missing_PAN']][['Clean_Emp_ID', 'Clean_Name', 'Clean_Mobile', 'Clean_Aadhaar', 'Clean_PF_DOJ', 'Designation']]
    no_both_df.columns = ['Emp ID', 'Employee Name', 'Mobile', 'Aadhaar', 'PF DOJ', 'Designation']
    no_both_df.to_excel(writer, sheet_name='Missing PAN & Address', index=False)

    # Sheet 4: Missing Bank Details
    no_bank_df = active_df[active_df['Missing_Bank']][['Clean_Emp_ID', 'Clean_Name', 'Clean_Mobile', 'Clean_PAN', 'Clean_Bank_Acc', 'Clean_Bank_IFSC']]
    no_bank_df.columns = ['Emp ID', 'Employee Name', 'Mobile', 'PAN', 'Bank Account', 'IFSC']
    no_bank_df.to_excel(writer, sheet_name='Missing Bank Details', index=False)

    # Sheet 5: Missing UAN
    no_uan_df = active_df[active_df['Missing_UAN']][['Clean_Emp_ID', 'Clean_Name', 'Clean_Mobile', 'Clean_PAN', 'Clean_PF_DOJ']]
    no_uan_df.columns = ['Emp ID', 'Employee Name', 'Mobile', 'PAN', 'PF DOJ']
    no_uan_df.to_excel(writer, sheet_name='Missing UAN (PF)', index=False)

# Format Excel workbook
wb = openpyxl.load_workbook(output_path)
header_fill = PatternFill(start_color="1F497D", end_color="1F497D", fill_type="solid")
header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")

for ws in wb.worksheets:
    ws.views.sheetView[0].showGridLines = True
    for col_idx, col in enumerate(ws.iter_cols(min_row=1, max_row=1), start=1):
        cell = col[0]
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
    
    # Auto fit column widths
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            val_str = str(cell.value or '')
            if len(val_str) > max_len:
                max_len = len(val_str)
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 50)

wb.save(output_path)
print("Generated Audit Workbook:", output_path)

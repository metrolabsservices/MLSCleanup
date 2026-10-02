# Metrolabs Employee Data Cleanup Engine: Architecture, Findings & Execution Plan

**Project**: Metrolabs Employee Master Data Consolidation & Cleanup  
**Repository**: `MLSCleanup`  
**Database**: SQLite (`database/mls_employees.db`)  
**Status**: In Progress — Stage 1 (Raw Ingestion & Schema Explorer Complete)  
**Next Phase**: Stage 2 (PF Standardization & Refinement: `refine_pf_*`)  
**Quickstart & Dashboard Guide**: See [README.md](../README.md)

---

## 1. Executive Summary & Objective

Metrolabs has employee records spanning **2022 to 2026** for approximately **400 distinct employees**, previously scattered across:
1. `Master DATABASE 2026 from Starting.xlsx`: Internal HR master tracker (836 rows across 69 columns).
2. `Metrolabs PF 2022-2026.xlsx`: 40 monthly PF/ECR registers and exit date sheets (2,601 rows).

### Primary Goals:
- Consolidate and deduplicate all records into a single, reliable **SQLite staging engine**.
- Provide live, dynamic **gap analysis** (missing PAN, Address, Bank details, UAN).
- Standardize all 40 PF sheets into clean, canonical **`refine_pf_*`** tables.
- Reconcile statutory identity records (UAN, PAN, Aadhaar) across sources.
- Deliver an audited, verified **Master Employee Workbook** for HR handover.

---

## 2. Completed Work & Current System State

### A. Strict Table Naming Standard
Following the strict rule **`raw_<workbook>_<sheet>`**:
- Master Workbook (`Master DATABASE 2026 from Starting.xlsx`):
  - `raw_master_employees` (836 rows, 70 columns including tracing `excel_row_num`).
  - `raw_master_interns` (80 rows, 22 columns).
- PF Workbook (`Metrolabs PF 2022-2026.xlsx`):
  - 40 tables named `raw_pf_<sheet_name>` (35 monthly registers, 4 exit registers, 1 bulk register).
- Metadata & Catalog:
  - `pf_sheet_catalog` (40 rows): Registry tracking raw sheet name, table name, target refined table name, row count, column count, and category.
  - `pf_sheet_mapping` (40 rows): Mapping table linking raw tables to refined tables (`PENDING_REFINEMENT`).

### B. Dynamic SQLite Views (100% Dynamic KPIs)
All metrics in the system are computed via live SQLite views:
- `view_valid_employees`: 722 real employee rows (filters out 82 blank rows and 32 empty stub IDs).
- `view_kpi_metrics`: Live summary aggregator.
- `view_missing_address`: 262 employees missing both permanent and temporary address.
- `view_missing_pan`: 263 employees missing valid 10-char PAN.
- `view_missing_pan_and_address`: 226 employees with double statutory gap.
- `view_missing_bank`: 345 employees missing account number or IFSC code.
- `view_missing_uan`: 604 employees missing UAN in the master tracker (to be filled from PF sheets).
- `view_duplicate_names`: 129 individuals who appear across 2 to 4 different rows (262 total duplicate rows).

### C. Web Application & Dashboard Architecture
Built with **FastAPI** (`app/server.py`) and a modern vanilla **HTML/CSS/JS** client (`app/static/`):
- **Page 1: 🗄️ DB Schema**:
  - Pure schema documentation: no KPI clutter, no sample data.
  - Left panel: Searchable table selector with category filter pills (`All`, `Master`, `PF`, `Exit`, `Views`).
  - Right panel: Columns definition table (`PRAGMA table_info`), SQL DDL code block with Copy button.
  - Bottom panel: Embedded interactive SQL Console with 1-click presets and live query execution.
- **Page 2: 📄 Raw Data**:
  - Full data grid explorer for `raw_master_employees`, `raw_master_interns`, and all 40 `raw_pf_*` tables with search and pagination.
- **Page 3: 🧹 Refined Data**:
  - Refinement status tracker (`pf_sheet_mapping`) and canonical schema specification.
- **Page 4: 📊 Audit & Cleanup**:
  - The 7 employee KPI cards live strictly on this page.
  - Sub-views: Gaps Checklist (filter by clicking KPI cards, export CSV) and Duplicate Clusters inspector.

---

## 3. Key Data Findings & Audit Summary

### A. Why ~400 Employees Has 754 Rows in Master Tracker
- Analysis revealed **389 unique PANs** and **418 unique Aadhaar numbers**.
- **129 employee names appear 2 to 4 times across different rows**.
- **Root Cause**: Different batches, increments, and joining records were appended over time without updating existing rows. One row often has their *Designation and Joining Date*, while another row has their *Employee ID, Address, and PAN*.
- **Resolution**: Consolidating these rows per individual will automatically resolve a large percentage of missing fields.

### B. PF Sheets Timeline Coverage (2,601 Records)
```text
2022: [ Jan ❌ | Feb ❌ | Mar ❌ | Apr ❌ | May ❌ | Jun ✅ | Jul ❌ | Aug ✅ | Sep ✅ | Oct ✅ | Nov ✅ | Dec ✅ ]
2023: [ Jan ✅ | Feb ✅ | Mar ✅ | Apr ❌ | May ✅ | Jun ❌ | Jul ✅ | Aug ❌ | Sep ✅ | Oct ✅ | Nov ✅ | Dec ✅ ]
2024: [ Jan ❌ | Feb ❌ | Mar ❌ | Apr ❌ | May ✅ | Jun ✅ | Jul ✅ | Aug ✅ | Sep ✅ | Oct ✅ | Nov ✅ | Dec ✅ ]
2025: [ Jan ✅ | Feb ✅ | Mar ✅ | Apr ✅ | May ✅ | Jun ❌ | Jul ❌ | Aug ❌ | Sep ✅ | Oct ✅ | Nov ✅ | Dec ✅ ]
```
- **35 Monthly Registers** contain high-quality UANs, PANs, Aadhaar, Bank Details, and Addresses for every employee on payroll.
- **4 Dedicated Exit Registers** contain over **300 confirmed relieving dates** to establish active vs. exited status.

---

## 4. Upcoming Phase: Refinement Plan (`refine_pf_*`)

### Step 1: Create Individual `refine_pf_*` Tables
Each of the 40 raw tables will be standardized into `refine_pf_*` tables with canonical columns:
- `emp_name` (Title Case, trimmed)
- `norm_name` (Uppercase clean string for exact cross-sheet matching)
- `uan` (12-digit string, non-digits stripped, `'N/A'` / `'New employee'` -> `NULL`)
- `pan` (10-char uppercase alphanumeric)
- `aadhaar` (12-digit string)
- `doj` (`YYYY-MM-DD` joining date)
- `exit_date` (`YYYY-MM-DD` from relieving/exit columns)
- `mobile`, `dob`, `gender`, `father_name`, `blood_group`
- `permanent_address`, `temporary_address` (`'Not Provided'` -> `NULL`)
- `bank_name`, `bank_account`, `bank_ifsc`
- `gross_salary`, `net_salary`
- Audit tracing columns: `raw_table_name`, `raw_excel_row_num`

### Step 2: Build Consolidated PF History Table (`refine_pf_all_history`)
Pool all 40 sheets into a single queryable table tagged with `period_year`, `period_month`, and `sheet_category`.

### Step 3: Build Deduplicated Unique PF Members Profile (`refine_pf_unique_members`)
Collapse 2,601 records to unique individuals:
- Universal statutory IDs (`uan`, `pan`, `aadhaar`)
- `earliest_pf_doj` & `latest_pf_period`
- `confirmed_exit_date` (from exit registers)
- `employment_status` (`EXITED` vs `ACTIVE_IN_PF`)
- Best address and bank details.

### Step 4: Cross-Matching Master Candidate Records
Match `view_valid_employees` against `refine_pf_unique_members` by:
1. Exact PAN match
2. Exact Aadhaar match
3. Normalized Name + Father Name / DOJ match
- **Expected Outcome**: Automatically populates the **604 missing UANs** and verifies current employment status.

---

## 5. Project Roadmap & TODOs Checklist

- [x] Create project structure (`data/input/`, `database/`, `scripts/`, `reports/`, `app/`)
- [x] Ingest `Master DATABASE 2026 from Starting.xlsx` into `raw_master_employees` and `raw_master_interns`
- [x] Create live SQLite views for dynamic KPIs and gap auditing
- [x] Export multi-tab Excel gap report (`reports/Metrolabs_Employee_Data_Gaps_Audit.xlsx`)
- [x] Ingest all 40 sheets of `Metrolabs PF 2022-2026.xlsx` into `raw_pf_*` tables
- [x] Create `pf_sheet_catalog` and `pf_sheet_mapping` tables
- [x] Build and launch FastAPI web app at `http://127.0.0.1:8000/`
- [x] Implement 4-page hierarchical navigation:
  - [x] 1. DB Schema (clean table tree, PRAGMA schema table, DDL, embedded SQL console)
  - [x] 2. Raw Data (master + 40 PF tables with search & pagination)
  - [x] 3. Refined Data (mapping registry & canonical specification)
  - [x] 4. Audit & Cleanup (KPI ribbon, gaps checklist, duplicate clusters)
- [x] Fix sidebar readability, text clipping, and clickability
- [ ] **TODO 1**: Execute `scripts/refine_pf_tables.py` to generate all `refine_pf_*` tables
- [ ] **TODO 2**: Build `refine_pf_all_history` and `refine_pf_unique_members`
- [ ] **TODO 3**: Update `pf_sheet_mapping` status to `REFINED`
- [ ] **TODO 4**: Execute cross-reconciliation script to populate missing UANs in master candidates
- [ ] **TODO 5**: Generate final Master Excel workbook with active and exited tabs for HR handover

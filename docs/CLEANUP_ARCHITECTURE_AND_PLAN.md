# Metrolabs Employee Data Cleanup Engine: Architecture, Findings & Execution Plan

**Project**: Metrolabs Employee Master Data Consolidation & Cleanup  
**Repository**: `MLSCleanup`  
**Database**: SQLite (`database/mls_employees.db`)  
**Status**: In Progress — Stage 2 Complete (PF Standardization & Golden Unique Member Profiles Built)  
**Next Phase**: Stage 3 (Cross-Reconciliation & Master Candidate Synthesis)  
**Quickstart & Dashboard Guide**: See [README.md](../README.md)

---

## 1. Executive Summary & Objective

Metrolabs has employee records spanning **2022 to 2026** for approximately **400 distinct employees**, previously scattered across:
1. `Master DATABASE 2026 from Starting.xlsx`: Internal HR master tracker (836 rows across 69 columns).
2. `Metrolabs PF 2022-2026.xlsx`: 41 monthly PF/ECR registers and exit date sheets (2,797 rows).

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
  - 41 tables named `raw_pf_<sheet_name>` (35 monthly registers, 5 exit registers including `raw_pf_exit_dates_sheet_03`, 1 bulk register).
- Metadata & Catalog:
  - `pf_sheet_catalog` (41 rows): Registry tracking raw sheet name, table name, target refined table name, row count, column count, and category.
  - `pf_sheet_mapping` (41 rows): Mapping table linking raw tables to refined tables (`REFINED`).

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
- **Page 1: 🗄️ DB Schema (Full-Width Workbench & SQL Explorer)**:
  - **Full-Width Workable Canvas**: Redesigned to span 100% viewport width without cramped sidebars, dynamically expanding vertically on zoom-out (e.g. 75% zoom) to display dozens of columns and rows comfortably.
  - **Top Toolbar Dropdown**: Categorized `<select>` dropdown grouping all 98 tables and views into optgroups (`Refined PF Master & Sheets`, `Master Raw Workbooks`, `PF Raw Monthly Sheets`, `Dynamic SQL Views`, `Catalogs & Staging Tables`) with row counts and metadata badges (`TABLE`/`VIEW`, Category, Rows & Cols).
  - **3 Subtab Pills**:
    1. `📋 Columns Schema`: Full-width `PRAGMA table_info` grid showing CID, Column Name, SQLite Type, Nullability, Default Value, and Primary Key.
    2. `📜 SQL DDL Definition`: Syntax-formatted `sqlite_master` DDL statement with a 1-click **Copy SQL DDL** button.
    3. `⚡ SQL Query Runner`: Interactive live SQL console auto-injected with `SELECT * FROM [<selected_table>] LIMIT 50;` on table switch, with 1-click presets (`LIMIT 50`, `COUNT(*)`, `KPI View`, etc.), and execution timing metrics.
- **Page 2: 📄 Raw Data**:
  - Full data grid explorer for `raw_master_employees`, `raw_master_interns`, and all 41 `raw_pf_*` tables with search and pagination.
- **Page 3: 🧹 Refined PF Data**:
  - Compact `.stat-pills-bar` displaying live summary metrics (Refined Tables: 44, Unique Members: 430, Verified UANs: 369, Confirmed Exits: 290).
  - Interactive Sub-Views:
    1. **Unique PF Member Profiles**: Deduplicated golden profiles (430 individuals, 0 duplicate statutory IDs) with live search and pagination. Status (Active vs. Exited) dynamically derived from `confirmed_exit_date`.
    2. **Embedded Monthly Exits Master Grid**: 111 exit records extracted from monthly sheet sub-tables (`refine_pf_embedded_exits`).
    3. **Refined Sheet Data Grid**: Dropdown sheet picker across all 41 standardized registers with search and pagination.
    4. **Refinement Status Tracker**: Live `pf_sheet_mapping` registry showing 100% (41/41) refined status.
    5. **Target Canonical Schema**: Reference specification of canonical attributes.
- **Page 4: 📊 Audit & Cleanup**:
  - The 7 employee KPI cards live strictly on this page.
  - Sub-views: Gaps Checklist (filter by clicking KPI cards, export CSV) and Duplicate Clusters inspector.

### D. Stage 2: PF Standardization Engine & Unique Members (Complete)
- **41 Individual `refine_pf_*` Tables**: Standardized canonical data for all 35 monthly registers, 5 exit registers (including `refine_pf_exit_dates_sheet_03`), and 1 bulk roster. Text comments like "Still Continuing" and "CONTINUE PAYROLL" are cleaned and discarded from date fields.
- **`refine_pf_embedded_exits` (111 rows)**: Combined master table for all secondary exit sub-tables located at the bottom of 23 monthly sheets.
- **`refine_pf_all_history` (2,743 rows)**: Longitudinal pooled repository of all payroll & exit appearances tagged with `period_year`, `period_month`, and `sheet_category`. Indexed on `norm_name`, `pan`, `uan`, and `aadhaar`. Serves as the **Option A (Faithful Excel Mirror)** audit ledger preserving verbatim provenance (`raw_table_name`, `raw_excel_row_num`).
- **`refine_pf_unique_members` (430 true unique golden profiles, strictly derived from PF sheets alone)**: Deduplicated via transitive identity resolution (Union-Find) resolving all split profiles. Contains 29 pure-PF canonical attributes (with redundant `employment_status` deleted, single source of truth is `confirmed_exit_date`): 0 duplicate UANs, 0 duplicate PANs, 0 duplicate Aadhaar, universal statutory IDs (369 UANs, 279 PANs, 261 Aadhaar, 77 ESI numbers), `earliest_pf_doj`, `confirmed_exit_date` (290 confirmed exit dates, 140 active in PF), `first_pf_period` & `latest_pf_period`, `total_pf_appearances`, split `permanent_address` & `temporary_address`, verified banking details (`bank_name`, `bank_account`, `bank_ifsc`), personal demographics (`father_name`, `dob`, `gender`, `marital_status`, `blood_group`, `mobile`), and last known compensation (`last_drawn_gross`, `last_drawn_basic`, `last_drawn_net`, `last_pf_deduction`).
- **Mapping Registry**: All 41 rows in `pf_sheet_mapping` and `pf_sheet_catalog` marked as `REFINED`.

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
- **5 Dedicated Exit Registers** contain over **400 confirmed relieving dates** to establish active vs. exited status (including `Exit Dates sheet 03` with 104 exit dates).

### C. Discovery & Handling of Embedded Monthly Exit Sub-Tables

#### 1. The Finding
- In addition to the 5 dedicated exit register sheets, **23 monthly PF sheets** contain an embedded secondary sub-table placed at the bottom, separated by blank rows from the main monthly payroll roster.
- **Sub-Table Header Pattern**:
  `Name of the employee | DATE OF JOINING | UAN.NO | RELIEVING DATE` (e.g., sheets `Nov-24`, `sep-23`, `May PF 24`, `March-25`, etc.).
- **Volume & Statutory Value**:
  - Contains **111 verified employee exit events** with exact names, joining dates, 12-digit UANs, and relieving dates.
  - Examples: `Ravali` (DOJ: 2023-09-04, Relieving: 2024-11-30), `Marisetty Harsha Nagendra` (DOJ: 2022-05-11, UAN: 101822662894, Relieving: 2023-07-25), `Challa Ravi` (DOJ: 2023-02-01, Relieving: 2023-07-28).

#### 2. Core Architectural Principle: "Raw is Raw"
- The raw tables (`raw_pf_*`) in SQLite remain **100% untouched and faithful** to the physical Excel workbooks. They preserve the full sheet contents, cell alignments, and physical row indices without modification or deletion.

#### 3. Execution Plan: Combined Master Table (`refine_pf_embedded_exits`)
Instead of altering raw tables or splitting them into fragments, all embedded sub-exit tables across the 23 sheets will be extracted into a single, unified master table:

```sql
CREATE TABLE refine_pf_embedded_exits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    emp_name TEXT NOT NULL,
    norm_name TEXT NOT NULL,
    uan TEXT,
    doj DATE,
    exit_date DATE,
    source_sheet_name TEXT NOT NULL,
    raw_excel_row_num INTEGER NOT NULL,
    raw_cells_json TEXT,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_embed_exit_norm_name ON refine_pf_embedded_exits(norm_name);
CREATE INDEX idx_embed_exit_uan ON refine_pf_embedded_exits(uan);
```

#### 4. Downstream Integration & Web UI Visibility
1. **Extraction Script**: Built via `scripts/extract_pf_embedded_exits.py` scanning the workbook sheets for sub-table headers and extracting the 111 records.
2. **Profile Enrichment**: `refine_pf_embedded_exits` feeds directly into the `refine_pf_unique_members` golden profile engine, marking individuals as `EXITED` and populating their `confirmed_exit_date`.
3. **Web UI Viewer**: Exposed in the dashboard (**Page 3: Refined Data**) with a dedicated data grid tab, search filter, and CSV export.

---

## 4. Completed Stage 2 & Upcoming Phase: Reconciliation Plan

### A. Stage 2 Accomplishments (Complete)
1. **Created 41 Canonical `refine_pf_*` Tables**:
   - Cleaned statutory identifiers: 12-digit numeric `uan`, 10-character uppercase `pan`, 12-digit `aadhaar`.
   - Cleaned dates into ISO `YYYY-MM-DD` format (`doj`, `exit_date`, `dob`).
   - Standardized 5 dedicated exit registers including `refine_pf_exit_dates_sheet_03` (196 rows, 104 exit dates).
   - Cleaned numbers for gross, net, basic, and PF deductions.
   - Preserved row traceability (`raw_table_name`, `raw_excel_row_num`).
2. **Built Combined Master Table for Embedded Monthly Exits (`refine_pf_embedded_exits`)**:
   - Extracted all 111 exit records across 23 monthly sheets with exact relieving dates and UANs.
3. **Built Consolidated `refine_pf_all_history` (2,743 Records - Option A Faithful Excel Mirror)**:
   - Longitudinal pooled view of all payroll and exit appearances.
   - Preserves exact Excel row lineage (`raw_table_name`, `raw_excel_row_num`).
   - Audited for duplicates: zero cluster-key artifacts exist. Preserves 94 duplicate entries originating from 3 redundant calendar month sheets in the raw workbook (`Sep-23` vs `Sept-23`, `May-24` vs `May-pf-24`, `Nov-2025 (61)` vs `November-2025`) and 16 intra-sheet secondary/exit entries.
   - Kept under **Option A** without lossy deduplication to preserve complete raw auditability.
4. **Built Deduplicated `refine_pf_unique_members` (430 True Unique Golden Profiles)**:
   - **Transitive Identity Resolution Engine**: Resolved the naive clustering split bug (which had inflated rows to 697) by implementing Connected Components (Union-Find) across PAN, UAN, Aadhaar, and Name+DOB.
   - **Zero Collision Guarantee**: 0 duplicate UANs, 0 duplicate PANs, 0 duplicate Aadhaar.
   - **29 Pure-PF Canonical Attributes**: 369 verified 12-digit statutory UANs, 279 PANs, 261 Aadhaar, 77 ESI numbers. Redundant `employment_status` column deleted in favor of single source of truth (`confirmed_exit_date`).
   - **Verified Exits**: 290 confirmed exit dates (`confirmed_exit_date IS NOT NULL`) and 140 active in PF (`confirmed_exit_date IS NULL`).
   - Retained longest comprehensive permanent and temporary address, verified bank accounts, demographics, and last drawn salaries.
5. **Interactive Web Dashboard Sub-Views**:
   - Unique Member Profiles explorer (430 profiles) with pagination, search, and CSV export.
   - Embedded Monthly Exits data grid (111 records) with sheet tracking.
   - Refined Sheet data grid with 41-table dropdown selector.
   - Mapping registry displaying 100% (41/41) `REFINED` status.

### B. Upcoming Phase: Stage 3 (Cross-Reconciliation & Master Employee Synthesis)
- **Step 1: Cross-Matching Master Candidate Records**:
  - Join `view_valid_employees` against `refine_pf_unique_members` by:
    1. Exact PAN match
    2. Exact Aadhaar match
    3. Normalized Name + Father Name / DOJ match
  - **Goal**: Automatically backfill the **604 missing UANs**, fill missing PANs/Addresses, and confirm Relieving Dates.
- **Step 2: Master Candidate Deduplication Engine**:
  - Merge the 129 multi-row clusters (262 rows) in the Master Tracker into golden employee records.
- **Step 3: Export Verified Master Excel Workbook**:
  - Generate multi-tab HR deliverable with separate sheets for `Active Employees`, `Exited Employees`, and `Interns`.

---

## 5. Project Roadmap & TODOs Checklist

- [x] Create project structure (`data/input/`, `database/`, `scripts/`, `reports/`, `app/`)
- [x] Ingest `Master DATABASE 2026 from Starting.xlsx` into `raw_master_employees` and `raw_master_interns`
- [x] Create live SQLite views for dynamic KPIs and gap auditing
- [x] Export multi-tab Excel gap report (`reports/Metrolabs_Employee_Data_Gaps_Audit.xlsx`)
- [x] Ingest all 41 sheets of `Metrolabs PF 2022-2026.xlsx` into `raw_pf_*` tables
- [x] Create `pf_sheet_catalog` and `pf_sheet_mapping` tables
- [x] Build and launch FastAPI web app at `http://127.0.0.1:8000/`
- [x] Implement 4-page hierarchical navigation:
  - [x] 1. DB Schema (clean table tree, PRAGMA schema table, DDL, embedded SQL console)
  - [x] 2. Raw Data (master + 41 PF tables with search & pagination)
  - [x] 3. Refined Data (mapping registry & canonical specification)
  - [x] 4. Audit & Cleanup (KPI ribbon, gaps checklist, duplicate clusters)
- [x] Fix sidebar readability, text clipping, and clickability
- [x] **TODO 1**: Execute `scripts/refine_pf_tables.py` to generate all 41 `refine_pf_*` tables (2,743 rows)
- [x] **TODO 2**: Build `refine_pf_all_history` (2,743 longitudinal rows, Option A Excel mirror) and `refine_pf_unique_members` (430 deduplicated golden profiles via Union-Find)
- [x] **TODO 3**: Update `pf_sheet_mapping` status to `REFINED` (41 of 41 completed)
- [x] **TODO 3b**: Upgrade UI Page 3 (Refined Data) with interactive sub-views (Unique Member Profiles data grid, Refined Sheet Explorer, and Mapping Registry)
- [x] **TODO 3c**: Extract and isolate embedded monthly exit sub-tables into canonical `refine_pf_embedded_exits` table (111 records) and add interactive UI viewer
- [x] **TODO 3d**: Ingest and process `Exit Dates sheet 03` (196 records, 104 exit dates) and enrich `refine_pf_unique_members` (430 true profiles, 369 UANs, 290 confirmed exits, 140 active in PF; deleted redundant employment_status)
- [ ] **TODO 4**: Execute cross-reconciliation script to match `view_valid_employees` against `refine_pf_unique_members` and backfill missing UANs, PANs, Addresses & confirmed exit dates
- [ ] **TODO 5**: Build deduplicated Master Candidate consolidation engine (resolving the 129 duplicate name clusters)
- [ ] **TODO 6**: Generate final Master Excel workbook with active and exited tabs for HR handover
- [ ] **TODO 7 (Docs Optimization for GitHub Pages)**: Update `scripts/organize_employee_docs.py` to skip `.docx` when a matching `.pdf` exists and deduplicate identical files by SHA-256 hash (pointing duplicate `doc_file_catalog` rows to the single file) so `docs/employee_docs/` stays under GitHub Pages' 1 GB limit
- [ ] **TODO 8 (Docs -> Master Enrichment)**: Build `scripts/enrich_master_from_docs.py` to backfill `refine_master_unique_employees` from `refine_docs_unique_profiles` (`emp_id`, `uan`, `pan`, `doj`, `confirmed_exit_date`, `bank_account`, `bank_ifsc`)

# Metrolabs Employee Data Cleanup Engine

A specialized data engineering and auditing pipeline designed to ingest, clean, consolidate, and deduplicate ~400 Metrolabs employee records scattered across Excel trackers and 40 PF registers into an audited SQLite database and deliver a verified Master Excel Workbook for HR.

---

## 🚀 Quick Start

### 1. One-Click Launcher (Windows)
Double-click the [`run.bat`](file:///e:/Metrolabs/repos/MLSCleanup/run.bat) script in the repository root:
- Automatically starts the FastAPI/Uvicorn server.
- Opens `http://127.0.0.1:8000` in your default browser.

### 2. Manual CLI Launch
```powershell
# From repository root:
python -m uvicorn app.server:app --host 127.0.0.1 --port 8000 --reload
```
Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)** to access the dashboard.

---

## 🖥️ Web Dashboard Tour

The application features a clean, 4-tier navigation layout:

| Page | Purpose & Key Features |
| :--- | :--- |
| **1. 🗄️ DB Schema** | **Pure schema dictionary & interactive SQL console.** Browse all 98 tables & views, view column definitions (`PRAGMA table_info`), copy DDL code, and run custom queries via the embedded SQL console. |
| **2. 📄 Raw Data** | **Verbatim spreadsheet data explorer.** Inspect `raw_master_employees`, `raw_master_interns`, and all 41 `raw_pf_*` monthly/exit tables with multi-field search and pagination. |
| **3. 🧹 Refined Data** | **Interactive refined data center & canonical specs.** Browse 430 deduplicated **Unique Member Profiles**, explore 111 embedded monthly exits (`refine_pf_embedded_exits`), explore all 41 standardized registers with sheet-by-sheet dropdown picker, and monitor mapping registry (100% refined). |
| **4. 📊 Audit & Cleanup** | **Dynamic KPI ribbon & resolution tools.** Real-time counters for statutory gaps (Missing PAN, Address, Bank, UAN), interactive Gaps Checklist with CSV export, and Duplicate Clusters viewer. |

---

## 📊 Current Audit Metrics (Live from SQLite Views)

All metrics are computed dynamically via SQLite views (`database/mls_employees.db`):

- **Master Rows Ingested**: 836 rows (722 valid employee records after filtering blank rows/stubs).
- **PF Rows Ingested**: 2,797 records across 41 sheets (35 monthly rosters + 5 exit registers).
- **Refined PF All History**: 2,743 rows across all 41 sheets (faithful Excel audit ledger).
- **Unique PF Member Profiles**: 430 true deduplicated golden profiles (369 verified UANs, 290 confirmed exits, 140 active in PF, 0 duplicate statutory IDs).
- **Estimated Unique Individuals**: ~389 to 418 distinct employees.
- **Duplicate Multi-Row Clusters**: **129 individuals** appear across 2 to 4 separate rows in the master sheet.
- **Critical Statutory Gaps to Resolve**:
  - Missing PAN: **263**
  - Missing Address: **262**
  - Missing Bank Details: **345**
  - Missing UAN: **604** *(to be enriched from 35 monthly PF registers)*

---

## 📁 Repository Structure

```
MLSCleanup/
├── run.bat                     # 1-click launcher (browser + uvicorn)
├── README.md                   # This project guide & quickstart
├── .gitignore                  # Git exclusions (Office locks, temp files, pycache)
│
├── app/                        # Web Dashboard (FastAPI + Vanilla Modern UI)
│   ├── server.py               # REST API endpoints & SQLite query runner
│   └── static/                 # Frontend assets (index.html, style.css, app.js)
│
├── data/
│   └── input/                  # Source Excel workbooks
│       ├── Master DATABASE 2026 from Starting.xlsx
│       └── Metrolabs PF 2022-2026.xlsx
│
├── database/                   # SQLite Engine
│   ├── mls_employees.db        # Core database (2.9 MB, 98 tables & views)
│   └── schema.sql              # Master DDL scripts
│
├── docs/                       # Technical Documentation
│   └── CLEANUP_ARCHITECTURE_AND_PLAN.md  # Deep engineering spec & execution plan
│
├── reports/                    # Generated Audit Reports
│   └── Metrolabs_Employee_Data_Gaps_Audit.xlsx # Multi-tab Excel audit report
│
└── scripts/                    # Python Data Pipeline
    ├── load_excel_to_sqlite.py           # Master sheet ingestion
    ├── load_pf_workbook_to_sqlite.py     # 40-sheet PF ingestion & cataloging
    ├── rename_to_raw_master.py           # Standardized naming migration
    ├── detailed_audit.py                 # Deep forensic analysis
    ├── generate_gap_report.py            # Excel gap report generator
    └── refine_pf_tables.py               # Stage 2 PF standardization & unique profile engine
```

---

## 📖 Deep Technical Documentation

For the complete technical specification, forensic duplicate analysis, PF timeline matrix, canonical schema definitions, and stage-by-stage implementation plan, see:

👉 **[docs/CLEANUP_ARCHITECTURE_AND_PLAN.md](file:///e:/Metrolabs/repos/MLSCleanup/docs/CLEANUP_ARCHITECTURE_AND_PLAN.md)**

"""
scripts/extract_employee_docs.py
================================
Metrolabs Employee Data Cleanup Engine: Employee Document Ingestion & Staging
Walks:
  - data/input/New Employee docs
  - data/input/Old Employees docs

Builds 3 staging/refined document tables in docs/mls_employees.db:
  1. doc_file_catalog           (1 row per file on disk + ingest_status)
  2. refine_docs_extracted      (1 row per parsed doc: canonical fields + raw_kv_json)
  3. refine_docs_unique_profiles (per-person aggregated profile via Union-Find:
                                  emp_id -> uan -> pan -> norm_name)

Does NOT modify refine_master_unique_employees.
"""

import json
import os
import re
import sqlite3
from collections import Counter, defaultdict
import docx
import openpyxl
import pandas as pd
import pypdf

DB_PATH = 'docs/mls_employees.db'
ROOTS = [
    ('New Employee docs', os.path.join('docs', 'raw_docs', 'New Employee docs')),
    ('Old Employees docs', os.path.join('docs', 'raw_docs', 'Old Employees docs')),
    ('HRMS Metrolabs docs', os.path.join('docs', 'raw_docs', 'HRMS Metrolabs docs')),
]

MONTH_MAP = {
    'jan': '01', 'january': '01',
    'feb': '02', 'february': '02',
    'mar': '03', 'march': '03', 'match': '03',
    'apr': '04', 'april': '04',
    'may': '05',
    'jun': '06', 'june': '06',
    'jul': '07', 'july': '07',
    'aug': '08', 'august': '08',
    'sep': '09', 'sept': '09', 'september': '09',
    'oct': '10', 'october': '10',
    'nov': '11', 'november': '11',
    'dec': '12', 'december': '12',
}


def clean_str(val):
    if val is None:
        return None
    s = re.sub(r'\s+', ' ', str(val)).strip()
    if not s or s.lower() in {'none', 'nan', 'null', '-', '--', 'n/a', 'na', 'nil'}:
        return None
    return s


def clean_name(val):
    s = clean_str(val)
    if not s:
        return None, None
    # Strip honorifics or trailing punctuation
    s = re.sub(r'^(mr\.?|ms\.?|mrs\.?|miss)\s+', '', s, flags=re.IGNORECASE).strip(' ,.-')
    if not s or len(s) < 2:
        return None, None
    title_name = s.title()
    norm = re.sub(r'[^A-Za-z0-9 ]', ' ', s.upper())
    norm = re.sub(r'\s+', ' ', norm).strip()
    if norm in {'NAME', 'EMPLOYEE NAME', 'TO WHOMSOEVER IT MAY CONCERN', 'CANDIDATE NAME', 'TEST', 'SAMPLE', 'RUPEES IN WORDS'} or re.fullmatch(r'X+', norm.replace(' ', '')):
        return None, None
    return title_name, norm


def clean_emp_id(val):
    s = clean_str(val)
    if not s:
        return None
    m = re.search(r'\b(MTL[A-Z0-9]{4,})\b', s.upper())
    return m.group(1) if m else None


def clean_uan(val):
    s = clean_str(val)
    if not s:
        return None
    digits = ''.join(c for c in s if c.isdigit())
    return digits if len(digits) == 12 else None


def clean_pan(val):
    s = clean_str(val)
    if not s:
        return None
    s = re.sub(r'\s+', '', s.upper())
    m = re.search(r'([A-Z]{5}[0-9]{4}[A-Z])', s)
    return m.group(1) if m else None


def clean_aadhaar(val):
    s = clean_str(val)
    if not s:
        return None
    digits = ''.join(c for c in s if c.isdigit())
    return digits if len(digits) == 12 else None


def clean_ifsc(val):
    s = clean_str(val)
    if not s:
        return None
    m = re.search(r'\b([A-Z]{4}0[A-Z0-9]{6})\b', s.upper())
    return m.group(1) if m else None


def clean_date(val):
    s = clean_str(val)
    if not s:
        return None
    s_cleaned = re.sub(r'(\d+)(st|nd|rd|th)', r'\1', s, flags=re.IGNORECASE)
    s_cleaned = re.sub(r'\bMatch\b', 'March', s_cleaned, flags=re.IGNORECASE)
    s_cleaned = re.sub(r',\s*', ', ', s_cleaned)
    s_cleaned = s_cleaned.lstrip('-').strip()
    is_iso = bool(re.match(r'^\d{4}-\d{2}-\d{2}', s_cleaned))
    try:
        dt = pd.to_datetime(s_cleaned, errors='coerce', dayfirst=not is_iso)
        if pd.isna(dt):
            dt = pd.to_datetime(s_cleaned, errors='coerce', dayfirst=is_iso)
        if not pd.isna(dt) and 1970 <= dt.year <= 2035:
            return dt.strftime('%Y-%m-%d')
    except Exception:
        pass
    return None


def clean_number(val):
    s = clean_str(val)
    if not s:
        return None
    m = re.search(r'([\d,]+(?:\.\d{1,2})?)', s.replace('/-', ''))
    if not m:
        return None
    try:
        return round(float(m.group(1).replace(',', '')), 2)
    except Exception:
        return None


def classify_file(filename, ext):
    n = filename.lower()
    if ext == '.lnk':
        return 'SHORTCUT_LNK'
    if ext == '.tmp' or n.startswith('~$') or ext == '.ini':
        return 'TEMP'
    if ext in {'.jpg', '.jpeg', '.png'}:
        return 'ID_IMAGE'
    if ext in {'.xls', '.xlsx'}:
        return 'EXCEL_SHEET'
    if any(k in n for k in ['payslip', 'pay slip', 'slip']):
        return 'PAYSLIP'
    if any(k in n for k in ['reliev', 'resign', 'experienc', 'exit', 'fnf']):
        return 'EXPERIENCE_RELIEVING'
    if any(k in n for k in ['offer', 'appointment', 'joining', 'hike', 'increment', 'appraisal', 'annexure']):
        return 'OFFER_LETTER'
    if any(k in n for k in ['aadhar', 'aadhaar', 'pan', 'uan', 'bank', 'passbook', 'cheque']):
        return 'STATUTORY_ID'
    if any(k in n for k in ['ssc', '10th', 'inter', 'degree', 'btech', 'mtech', 'mca', 'mba', 'mark', 'certif', 'convoc', 'provis']):
        return 'EDUCATION'
    if any(k in n for k in ['resume', 'cv']):
        return 'RESUME'
    return 'OTHER'


def extract_text_from_docx(path):
    doc = docx.Document(path)
    lines = []
    for p in doc.paragraphs:
        t = p.text.strip()
        if t:
            lines.append(t)
    for tbl in doc.tables:
        for row in tbl.rows:
            seen = set()
            for cell in row.cells:
                ct = cell.text.strip()
                if ct and ct not in seen:
                    seen.add(ct)
                    for sub in ct.splitlines():
                        if sub.strip():
                            lines.append(sub.strip())
    return '\n'.join(lines)


def extract_text_from_pdf(path):
    reader = pypdf.PdfReader(path)
    parts = []
    for page in reader.pages[:5]:
        txt = page.extract_text() or ''
        if txt.strip():
            parts.append(txt)
    return '\n'.join(parts)


def extract_text_from_xlsx(path):
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    parts = []
    for sname in wb.sheetnames[:3]:
        ws = wb[sname]
        for idx, row in enumerate(ws.iter_rows(values_only=True)):
            if idx >= 150:
                break
            vals = [str(v).strip() for v in row if v is not None and str(v).strip() != '']
            if vals:
                parts.append(' | '.join(vals))
    wb.close()
    return '\n'.join(parts)


def parse_kv_and_fields(text, doc_category):
    kv = {}
    # Extract Label: Value pairs from lines (supporting multi-pair payslip lines cleanly)
    label_pattern = re.compile(
        r'([A-Za-z][A-Za-z0-9 ./()_-]{1,35}?)\s*:\s*([^\n:]{1,80}?)(?=\s+(?:Employee|Emp|Joining|Designation|Department|Location|PAN|UAN|Aadhaar|Aadhar|PF|PT|TDS|LOP|Effective|Work|Bank|IFSC|Account|Date|Annual|Monthly|CTC|Start|Relieving|Exit|Gross|Net|Total|Father|Mother|Mobile|Contact|Email|DOB)\b[^:\n]{0,25}\s*:|$)'
    )
    for line in text.splitlines():
        line_clean = re.sub(r'\s+', ' ', line).strip()
        if not line_clean:
            continue
        for m in label_pattern.finditer(line_clean):
            k = m.group(1).strip(' .-')
            v = m.group(2).strip(' .-')
            if k and v and len(k) <= 40:
                kv.setdefault(k, v)

    def find_kv(aliases):
        for ak in aliases:
            for k, v in kv.items():
                if ak in k.lower():
                    return v
        return None

    # Canonical field extraction
    emp_name_raw = find_kv(['name of the employee', 'employee name', 'candidate name', 'name'])
    emp_name, norm_name = clean_name(emp_name_raw)

    emp_id = clean_emp_id(find_kv(['employee no', 'employee id', 'emp id', 'emp no', 'emp code', 'employee code']))
    if not emp_id:
        emp_id = clean_emp_id(text)

    uan = clean_uan(find_kv(['uan number', 'uan no', 'uan']))
    if not uan:
        m_uan = re.search(r'UAN(?:\s*No\.?|\s*Number)?\s*[:\-]?\s*(\d{12})', text, re.IGNORECASE)
        if m_uan:
            uan = m_uan.group(1)

    pan = clean_pan(find_kv(['pan number', 'pan no', 'pan card', 'pan']))
    if not pan:
        m_pan = re.search(r'PAN(?:\s*No\.?|\s*Number|\s*Card)?\s*[:\-]?\s*([A-Z]{5}[0-9]{4}[A-Z])', text, re.IGNORECASE)
        if m_pan:
            pan = m_pan.group(1).upper()
        elif doc_category == 'PAYSLIP':
            m_pan2 = re.search(r'\b([A-Z]{5}[0-9]{4}[A-Z])\b', text.upper())
            if m_pan2:
                pan = m_pan2.group(1)

    aadhaar = clean_aadhaar(find_kv(['aadhar', 'aadhaar']))
    doj = clean_date(find_kv(['joining date', 'date of joining', 'doj', 'start date of assignment', 'start date']))
    exit_date = clean_date(find_kv(['relieving date', 'date of exit', 'last working', 'lwd', 'exit date']))

    # Experience / Relieving letter patterns
    if doc_category == 'EXPERIENCE_RELIEVING' or (not emp_name and ('certify that' in text.lower() or 'relieved' in text.lower())):
        if not emp_name:
            m_cert = re.search(
                r'certify that\s+(?:Mr\.?|Ms\.?|Mrs\.?)?\s*([A-Za-z][A-Za-z .]{2,50}?)(?:,|\s+has\s+worked|\s+worked)',
                text, re.IGNORECASE
            )
            if m_cert:
                emp_name, norm_name = clean_name(m_cert.group(1))
        if not emp_name:
            m_to = re.search(
                r'(?:^|\n)\s*To\s*,?\s*\n+\s*(?:Mr\.?|Ms\.?|Mrs\.?)?\s*([A-Za-z][A-Za-z .]{2,45}?)(?:,|\n)',
                text, re.IGNORECASE
            )
            if m_to:
                emp_name, norm_name = clean_name(m_to.group(1))

        m_from_to = re.search(
            r'from\s+([0-9A-Za-z ,\-]{6,25}?20\d{2})\s+(?:to|till|until)\s+([0-9A-Za-z ,\-]{6,25}?20\d{2})',
            text, re.IGNORECASE
        )
        if m_from_to:
            d1 = clean_date(m_from_to.group(1))
            d2 = clean_date(m_from_to.group(2))
            if d1 and not doj:
                doj = d1
            if d2 and not exit_date:
                exit_date = d2

        if not exit_date:
            m_rel = re.search(
                r'relieved\b[\s\S]{0,140}?(?:with effect from|w\.e\.f\.?|from)\s+(?:the closing hours of\s+)?([0-9A-Za-z ,\-]{6,25}?20\d{2})',
                text, re.IGNORECASE
            )
            if m_rel:
                exit_date = clean_date(m_rel.group(1))

    designation = clean_str(find_kv(['designation', 'position', 'role']))
    if not designation:
        m_des = re.search(r'designation at the time of leaving was\s+([A-Za-z0-9 &/.-]{2,50})', text, re.IGNORECASE)
        if m_des:
            designation = clean_str(m_des.group(1).rstrip('.'))

    department = clean_str(find_kv(['department', 'dept']))
    location = clean_str(find_kv(['work location', 'location']))

    payslip_period = None
    m_per = re.search(r'(?:month of|payslip for|pay-slip for|payslip)\s+([A-Za-z]+)\s*[-,]?\s*(20\d{2})', text, re.IGNORECASE)
    if m_per:
        mo = MONTH_MAP.get(m_per.group(1).lower())
        if mo:
            payslip_period = f"{m_per.group(2)}-{mo}"

    # 2022-2023 Horizontal-header payslip layout (no colons: Name above PAYSLIP, column headers on next line)
    if doc_category == 'PAYSLIP':
        lines_nz = [re.sub(r'\s+', ' ', l).strip() for l in text.splitlines() if l.strip()]
        for li, ln in enumerate(lines_nz[:5]):
            if 'payslip' in ln.lower() and li > 0 and not emp_name:
                cand_name = lines_nz[li - 1]
                if not any(k in cand_name.lower() for k in ['metrolabs', 'payslip', 'salary', 'emp no']):
                    emp_name, norm_name = clean_name(cand_name)
        for li, ln in enumerate(lines_nz):
            if 'date of joining' in ln.lower() and not doj and li + 1 < len(lines_nz):
                m_dt = re.search(r'([A-Za-z]+\s+\d{1,2},?\s+20\d{2}|\d{1,2}[-/]\d{1,2}[-/]20\d{2})', lines_nz[li + 1])
                if m_dt:
                    doj = clean_date(m_dt.group(1))
            if 'bank account' in ln.lower() and li + 1 < len(lines_nz):
                m_ba = re.search(r'\b(\d{9,18})\b', lines_nz[li + 1])
                if m_ba:
                    kv.setdefault('Bank Account', m_ba.group(1))

    gross = clean_number(find_kv(['total earnings', 'actual gross', 'gross salary', 'gross']))
    net_pay = clean_number(find_kv(['net pay for the month', 'net pay', 'net salary', 'take home']))
    pf_ded = None
    m_pf = re.search(r'\bPF\s+([\d,]+\.\d{2})', text)
    if m_pf:
        pf_ded = clean_number(m_pf.group(1))

    ctc = clean_number(find_kv(['annual ctc', 'monthly ctc', 'ctc']))
    bank_account = clean_str(find_kv(['bank account', 'account no', 'a/c no']))
    bank_ifsc = clean_ifsc(find_kv(['ifsc']) or text)

    return {
        'emp_name': emp_name,
        'norm_name': norm_name,
        'emp_id': emp_id,
        'uan': uan,
        'pan': pan,
        'aadhaar': aadhaar,
        'doj': doj,
        'exit_date': exit_date,
        'designation': designation,
        'department': department,
        'location': location,
        'payslip_period': payslip_period,
        'gross_salary': gross,
        'net_pay': net_pay,
        'pf_deduction': pf_ded,
        'ctc': ctc,
        'bank_account': bank_account,
        'bank_ifsc': bank_ifsc,
        'raw_kv_json': json.dumps(kv, ensure_ascii=False) if kv else None,
        'raw_text_preview': clean_str(text[:500]),
    }


def first_non_empty(vals):
    for v in vals:
        if v is not None and str(v).strip() != '':
            return v
    return None


def main():
    print("=" * 70)
    print("  PHASE 1: EMPLOYEE DOCS CATALOG, EXTRACTION & UNIQUE PROFILES")
    print("=" * 70)

    catalog_rows = []
    extracted_rows = []
    file_id = 0

    for root_label, root_path in ROOTS:
        if not os.path.exists(root_path):
            print(f"  [WARN] Missing folder: {root_path}")
            continue
        for dirpath, _, filenames in os.walk(root_path):
            for fn in sorted(filenames):
                file_id += 1
                full_path = os.path.join(dirpath, fn)
                rel_path = os.path.relpath(full_path, root_path)
                parts = rel_path.split(os.sep)
                emp_folder = parts[0] if len(parts) > 1 else '(root)'
                ext = os.path.splitext(fn)[1].lower()
                doc_cat = classify_file(fn, ext)
                try:
                    fsize = os.path.getsize(full_path)
                except Exception:
                    fsize = 0

                status = 'SKIPPED_UNSUPPORTED'
                err_msg = None
                parsed_data = None

                if doc_cat == 'SHORTCUT_LNK':
                    status = 'SKIPPED_SHORTCUT'
                elif doc_cat == 'TEMP':
                    status = 'SKIPPED_TEMP'
                elif doc_cat == 'ID_IMAGE':
                    status = 'SKIPPED_IMAGE'
                elif ext == '.xls':
                    status = 'SKIPPED_LEGACY_XLS'
                elif ext in {'.docx', '.pdf', '.xlsx'}:
                    try:
                        if ext == '.docx':
                            txt = extract_text_from_docx(full_path)
                        elif ext == '.pdf':
                            txt = extract_text_from_pdf(full_path)
                        else:
                            txt = extract_text_from_xlsx(full_path)

                        if not txt or len(txt.strip()) < 10:
                            status = 'SKIPPED_EMPTY'
                        else:
                            parsed = parse_kv_and_fields(txt, doc_cat)
                            if any(parsed[k] for k in ('emp_name', 'emp_id', 'uan', 'pan', 'aadhaar', 'doj', 'exit_date', 'bank_account', 'bank_ifsc')):
                                status = 'PARSED'
                                parsed_data = {
                                    'file_id': file_id,
                                    'source_root': root_label,
                                    'employee_folder': emp_folder,
                                    'file_name': fn,
                                    'doc_category': doc_cat,
                                    **parsed,
                                }
                            else:
                                status = 'SKIPPED_NO_IDENTITY'
                    except Exception as e:
                        status = 'ERROR'
                        err_msg = str(e)[:200]

                catalog_rows.append({
                    'id': file_id,
                    'source_root': root_label,
                    'employee_folder': emp_folder,
                    'relative_path': rel_path,
                    'file_name': fn,
                    'file_ext': ext or '(none)',
                    'file_size_bytes': fsize,
                    'doc_category': doc_cat,
                    'ingest_status': status,
                    'error_message': err_msg,
                })
                if parsed_data:
                    extracted_rows.append(parsed_data)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    df_cat = pd.DataFrame(catalog_rows)
    cur.execute("DROP TABLE IF EXISTS doc_file_catalog")
    df_cat.to_sql('doc_file_catalog', conn, if_exists='replace', index=False)
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_doc_cat_id ON doc_file_catalog(id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_doc_cat_status ON doc_file_catalog(ingest_status)")

    df_ext = pd.DataFrame(extracted_rows)
    cur.execute("DROP TABLE IF EXISTS refine_docs_extracted")
    df_ext.to_sql('refine_docs_extracted', conn, if_exists='replace', index=False)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_doc_ext_file ON refine_docs_extracted(file_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_doc_ext_emp_id ON refine_docs_extracted(emp_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_doc_ext_uan ON refine_docs_extracted(uan)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_doc_ext_pan ON refine_docs_extracted(pan)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_doc_ext_norm ON refine_docs_extracted(norm_name)")

    # Build refine_docs_unique_profiles via Union-Find: emp_id -> uan -> pan -> norm_name
    n = len(extracted_rows)
    parent = list(range(n))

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

    for key in ('emp_id', 'uan', 'pan'):
        groups = defaultdict(list)
        for idx, r in enumerate(extracted_rows):
            if r[key]:
                groups[r[key]].append(idx)
        for idxs in groups.values():
            for o in idxs[1:]:
                union(idxs[0], o)

    norm_groups = defaultdict(list)
    tok_groups = defaultdict(list)
    compact_groups = defaultdict(list)
    for idx, r in enumerate(extracted_rows):
        if r['norm_name']:
            norm_groups[r['norm_name']].append(idx)
            tok_key = ' '.join(sorted(r['norm_name'].split()))
            tok_groups[tok_key].append(idx)
            compact_key = r['norm_name'].replace(' ', '')
            if len(compact_key) >= 5:
                compact_groups[compact_key].append(idx)

    for grp_map in (norm_groups, tok_groups, compact_groups):
        for idxs in grp_map.values():
            eids = {extracted_rows[i]['emp_id'] for i in idxs if extracted_rows[i]['emp_id']}
            uans = {extracted_rows[i]['uan'] for i in idxs if extracted_rows[i]['uan']}
            pans = {extracted_rows[i]['pan'] for i in idxs if extracted_rows[i]['pan']}
            if len(eids) <= 1 and len(uans) <= 1 and len(pans) <= 1:
                for o in idxs[1:]:
                    union(idxs[0], o)

    clusters = defaultdict(list)
    for idx, r in enumerate(extracted_rows):
        clusters[find(idx)].append(r)

    unique_doc_profiles = []
    for _, recs in clusters.items():
        best_emp_id = first_non_empty(r['emp_id'] for r in recs)
        best_uan = first_non_empty(r['uan'] for r in recs)
        best_pan = first_non_empty(r['pan'] for r in recs)
        best_aad = first_non_empty(r['aadhaar'] for r in recs)
        names = [r['emp_name'] for r in recs if r['emp_name']]
        best_name = sorted(names, key=len, reverse=True)[0] if names else None
        best_norm = first_non_empty(r['norm_name'] for r in recs)

        if best_emp_id:
            ckey = f"EMPID:{best_emp_id}"
        elif best_uan:
            ckey = f"UAN:{best_uan}"
        elif best_pan:
            ckey = f"PAN:{best_pan}"
        else:
            ckey = f"NAME:{best_norm or recs[0]['employee_folder']}"

        dojs = sorted(r['doj'] for r in recs if r['doj'])
        exits = sorted(r['exit_date'] for r in recs if r['exit_date'])
        periods = sorted(r['payslip_period'] for r in recs if r['payslip_period'])
        payslip_recs = sorted([r for r in recs if r['payslip_period']], key=lambda x: x['payslip_period'], reverse=True)

        unique_doc_profiles.append({
            'cluster_key': ckey,
            'emp_name': best_name,
            'norm_name': best_norm,
            'emp_id': best_emp_id,
            'uan': best_uan,
            'pan': best_pan,
            'aadhaar': best_aad,
            'earliest_doj': dojs[0] if dojs else None,
            'confirmed_exit_date': exits[-1] if exits else None,
            'latest_payslip_period': periods[-1] if periods else None,
            'latest_designation': first_non_empty([r['designation'] for r in payslip_recs] + [r['designation'] for r in recs]),
            'department': first_non_empty(r['department'] for r in recs),
            'location': first_non_empty(r['location'] for r in recs),
            'last_gross': first_non_empty(r['gross_salary'] for r in payslip_recs),
            'last_net_pay': first_non_empty(r['net_pay'] for r in payslip_recs),
            'last_pf_deduction': first_non_empty(r['pf_deduction'] for r in payslip_recs),
            'ctc': first_non_empty(r['ctc'] for r in recs),
            'bank_account': first_non_empty(r['bank_account'] for r in recs),
            'bank_ifsc': first_non_empty(r['bank_ifsc'] for r in recs),
            'doc_count': len(recs),
            'doc_categories': ', '.join(sorted({r['doc_category'] for r in recs})),
            'source_roots': ', '.join(sorted({r['source_root'] for r in recs})),
            'employee_folders': ', '.join(sorted({r['employee_folder'] for r in recs})),
            'file_ids': ', '.join(str(r['file_id']) for r in recs),
        })

    df_uniq = pd.DataFrame(unique_doc_profiles)
    cur.execute("DROP TABLE IF EXISTS refine_docs_unique_profiles")
    df_uniq.to_sql('refine_docs_unique_profiles', conn, if_exists='replace', index=False)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_doc_uniq_emp_id ON refine_docs_unique_profiles(emp_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_doc_uniq_uan ON refine_docs_unique_profiles(uan)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_doc_uniq_pan ON refine_docs_unique_profiles(pan)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_doc_uniq_norm ON refine_docs_unique_profiles(norm_name)")

    conn.commit()
    conn.close()

    status_counts = Counter(r['ingest_status'] for r in catalog_rows)
    print(f"  [OK] doc_file_catalog: {len(catalog_rows)} files")
    for k, v in status_counts.most_common():
        print(f"       - {k:<22}: {v}")
    print(f"  [OK] refine_docs_extracted      : {len(df_ext)} parsed documents")
    print(f"  [OK] refine_docs_unique_profiles: {len(df_uniq)} unique person profiles")
    if len(df_uniq):
        print(f"       - With Emp ID    : {df_uniq['emp_id'].notna().sum()}")
        print(f"       - With UAN       : {df_uniq['uan'].notna().sum()}")
        print(f"       - With PAN       : {df_uniq['pan'].notna().sum()}")
        print(f"       - With DOJ       : {df_uniq['earliest_doj'].notna().sum()}")
        print(f"       - With Exit Date : {df_uniq['confirmed_exit_date'].notna().sum()}")
    print("=" * 70)


if __name__ == '__main__':
    main()

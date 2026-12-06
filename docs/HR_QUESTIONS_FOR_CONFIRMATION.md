# HR Data Clarification & Confirmation Checklist

This document lists every ambiguous record, ID conflict, duplicate stub, and invalid statutory ID discovered across `Master DATABASE 2026`, `Metrolabs PF 2022-2026`, and `Employee Docs` that requires **HR confirmation** before merging or overwriting `refine_master_unique_employees`.

---

## 1. Master-Internal Stub Duplicates (7 Exact-Name Groups — 10 Extra Rows)
Each of these employees appears multiple times in `Master DATABASE 2026` with **different or blank `Employee. ID`s** where one row is a blank stub. Please confirm if each group is the **same person** (and which `Employee. ID` to keep):

1. **Gandham Anjaneyulu**
   - Row `24` (`emp_id` blank, DOJ `2021-02-01`)
   - Rows `99, 332` (`MTLHSD21023`, PAN `DCUPA6689A`, Aadhaar `886899298612`, Mobile `8096427101`)
   - Row `435` (`MTLHSD21126`, all other fields blank)
2. **Bembadi Prashanth Reddy**
   - Row `59` (`emp_id` blank, Mobile `9666143638`)
   - Row `383` (`MTLHSD21074`, all other fields blank)
   - Row `531` (`MTLHSD21212`, UAN `101408565238`, PAN `CGIPB1665G`, Aadhaar `763141701844`, Mobile `9666143638`)
3. **Abhilash L**
   - Row `158` (`emp_id` blank, DOJ `2022-01-01`)
   - Row `327` (`MTLHSD21018`, all other fields blank)
   - Row `495` (`MTLHSD211856`, DOJ `2022-01-01`)
4. **Rachakatla Srikanth**
   - Row `557` (`MTLHSD21238`, UAN `101680269872`, PAN `HDBPS6569D`, Aadhaar `807066338253`, Mobile `9848459850`)
   - Row `669` (`MTLHSD21349`, all other fields blank)
5. **Oleti Ratnababu**
   - Row `644` (`MTLHSD21324`, UAN `102096196042`, PAN `ELOPR8306B`, Aadhaar `983420408606`, Mobile `7075752396`)
   - Row `668` (`MTLHSD21348`, all other fields blank)
6. **P Arjuna Rao**
   - Row `653` (`MTLHSD21333`, all other fields blank in raw; linked to `DMNPP9220F` in docs)
   - Row `712` (`MTLHSD21392`, PAN `EDLPA2330D`, Aadhaar `368077176263`, Mobile `6302049295`)
   - *(Note: Also check Conflict #3 below — is `P Arjuna Rao` 1 person or 2 different people?)*
7. **Alimineti Sriramulu**
   - Row `681` (`MTLHSD21361`, all fields blank)
   - Row `710` (`MTLHSD21390`, all fields blank)

*(Note: `Gonugunta Rohith` has 2 rows `MTLHD21316` / `EGOPR1466M` and `MTLHD21315` / `FGHPR2473A` with completely different PAN, Aadhaar, and Mobile — confirmed 2 different people.)*

---

## 2. Swapped-Name & Spelling-Typo Pairs in Master (6 Pairs)
Please confirm if each pair is the **same person**:

1. `Alabotharam.Sandeep` (`MTLHJSD008`, row `10`, PAN `AOUPA4260J`) ↔ `Sandeep Alabotharam` (`MTLHSD21035`, row `344`, blank stub)
2. `Amrutham Pranay Sai` (`MTLHSD21414`, row `734`, UAN `102228813789`, PAN `CJPPA7443F`) ↔ `Pranay Sai Amrutham` (`MTLHSD21356`, row `676`, blank stub)
3. `Satish Reddy Mogulla` (row `26`, no IDs) ↔ `Satish Reddu Mogulla` (`MTLHSD21432`, row `752`)
4. `Bathina Viswanandha Siddhartha` (row `40`, no IDs) ↔ `Bathina Viswanadha Siddhartha` (`MTLHSD21042`, row `351`)
5. `Prashant John` (`MTLHD21237`, row `178`) ↔ `Prashanth John` (`MTLHD21306`, row `248`)
6. `K. Kranthi Kumar` (`MTLHSD21145`, rows `117, 454`) ↔ `Nakka Kranthi Kumar` (`MTLHSD211863`, row `502`) — *both share the same Date of Birth*.

---

## 3. ID Conflicts Between Master, PF, and Docs (11 Cases — Need Ground Truth)
These records share the same name/ID but have **conflicting** statutory IDs across sources. Which value is correct?

| Employee | Emp ID | Field | Master Value | PF Value |
| :--- | :--- | :--- | :--- | :--- |
| **Alijala Venu Kumar** | `MTLHD21226` | Aadhaar | `258213097070` | `831622278689` |
| **Challa Ravi** | `MTLHSD21230` | Aadhaar | `718486239689` | `718486236989` *(69 vs 96)* |
| **Parsa Vooha Prasanna** | `MTLHSD21308` | PAN | `BWLPN7795P` | `BWLPN7792P` *(5 vs 2)* |
| **Voggu Bhaskar** | `MTLHSD21383` | PAN | `DOOPB6422M` | `DODPB6422M` *(O vs D)* |
| **Mohammad Shaik Ahmad** | `MTLHSD21423` | UAN | `102152048229` | `101745419832` |
| **Priyadharshini M** | `MTLHSD21450` | UAN | `102278645710` | `110047728795` |
| **Nalla Jayanth** | `MTLHSD21315` | UAN / PAN / Aadhaar | `102147803083` / `COCPN1035A` / `379269193690` | `101692375356` / `CPUPB6792K` / `476583396979` |
| **Samayamanthri Satya Surya Nagendra Murthy** | `MTLHSD21320` | PAN / Aadhaar | `HDXPS4506Q` / `423038204111` | `BXDPV4805P` / `947338901635` |
| **P Arjuna Rao** | `MTLHSD21333` | PAN | `DMNPP9220F` *(from Docs)* | `EDLPA2330D` |
| **Gonugunta Rohith** | `MTLHD21315` | PAN / Aadhaar | `FGHPR2473A` / `661182225264` | `EGOPR1466M` / `938557344668` *(matches `MTLHD21316`)* |

---

## 4. Remaining Name-Only PF → Master Matches (15 Profiles)
These match by exact normalized name only (no secondary anchor matched). Please confirm if the PF UAN / PAN / Exit Date belongs to the Master employee:

| Master Name | Emp ID | Master DOJ | PF UAN | PF PAN | PF DOJ | PF Exit Date |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Palanati Praveen Reddy** | `-` (row 30) | `-` | `101730454481` | `-` | `2021-07-01` | `-` |
| **Kaki Suresh Babu** | `-` (row 41) | `-` | `101749873633` | `-` | `2021-09-01` | `-` |
| **Ranavena Sunny Pavan** | `MTLHD21216` | `2021-10-18` | `101763985662` | `-` | `2021-11-01` | `-` |
| **Chetla.Sai Kiran** | `MTLHD21231` | `2021-10-21` | `101621228234` | `-` | `2021-09-22` | `-` |
| **Thota Ajay Kumar** | `MTLHD21221` | `2021-11-17` | `101763985691` | `-` | `2021-11-01` | `-` |
| **Nikadi Vinay Kumar** | `MTLHD21246` | `2022-01-19` | `101783963474` | `-` | `2022-01-01` | `-` |
| **Gangula Pavan Kumar** | `MTLHD21249` | `2022-01-22` | `101783963501` | `-` | `2022-01-01` | `2022-09-01` |
| **Busa Sai Teja Yadav** | `MTLHD21255` | `2022-02-01` | `101803734108` | `-` | `2022-12-30` | `2022-09-30` |
| **Domala Murali** | `MTLHD21263` | `2022-02-19` | `101794484113` | `-` | `2023-03-13` | `2022-09-29` |
| **Badugu Manish Kumar** | `MTLHD21326` | `2002-10-26` *(DOB in DOJ)* | `101854565194` | `-` | `2022-07-01` | `2023-03-30` |
| **Jakkapally Shireesha** | `MTLHD21333` | `-` | `101770038756` | `-` | `2022-08-07` | `2022-08-26` |
| **Gona Prashanthi** | `MTLHSD21327` | `-` | `-` | `BCAPG3727P` | `2024-05-02` | `2024-08-30` |
| **Madhu Sudhan** | `MTLHSD21328` | `-` | `-` | `ENHPS7245M` | `2021-11-10` | `-` |
| **Sayed Mujeeb Ahmed** | `MTLHSD21371` | `-` | `102152048229` | `FZWPS8549N` | `2025-05-02` | `2026-04-10` |
| **Sankoju Upendar** | `MTLHSD21373` | `-` | `010182868330` | `LXQPS3921Q` | `2022-08-05` | `2025-10-30` |

---

## 5. Remaining Name-Only Docs → Master Matches (2 Profiles)
1. **Peddireddy Pragna Bharathi** (`MTLHSD21047`, Master DOJ `2021-09-13`) ↔ Experience Letter has `2020-03-09` to `2022-05-30` — is that a prior internship/tenure or same person?
2. **Makireddy Samyukta** (`MTLHSD21341`, Master DOJ blank) ↔ Offer Letter has DOJ `2024-10-28` — confirm?

---

## 6. Invalid / Corrupted PANs (15 Rows) & Aadhaars (14 Rows) in `Master DATABASE 2026`
These failed format validation and were nulled out during refinement—HR needs to verify the correct values:

### Invalid PANs (`!= 5 letters + 4 digits + 1 letter`)
- Row `8`: `Kota. Raj kumar` → `DIQPR724OC` (`O` instead of `0`?)
- Row `14`: `GARIKI NITHIN PRAKASH` → `BZBPG860R` (9 chars, missing 1 digit)
- Rows `81, 413`: `M. Priyatham Reddy` / `Mekala. Priyatham Reddy` → `ZQPM8945Q` (9 chars)
- Rows `149, 486`: `Pujari Tejasree` → `BRTPTI666E` (`I` instead of `1`?)
- Row `241` (`MTLHD21299`): `Sambaga purshotham` → `PJQPS858440Q` (12 chars, extra digit)
- Row `269` (`MTLHD21327`): `Malipatel Shivakumar` → `NSAP8655A` (9 chars)
- Row `274` (`MTLHD21332`): `Dewarakonda Revathi` → `EXZVPR6958C` (11 chars)
- Row `385` (`MTLHSD21076`): `Gunda Yaswanth` → `CZ0PG7565H` (`0` instead of `O`?)
- Row `411` (`MTLHSD21102`): `Uppula Gowthami` → `DPXPG22760` (`0` instead of `D`?)
- Row `574` (`MTLHSD21255`): `G Srikanth` → `CLDPG34040` (`0` instead of `Q`?)
- Row `598` (`MTLHSD21279`): `putta sathish` → `BKBP0863J` (9 chars)
- Row `630` (`MTLHSD21311`): `Ande Nagendra Reddy` → `AKTPAO194J` (`O` instead of `0`?)
- Row `747` (`MTLHSD21427`): `HANIMI REDDY MEKA` → `Married` (cell shifted)

### Invalid Aadhaars (`!= 12 digits`)
- Rows `21, 22, 23, 24`: `VIJAYAKUMAR MANJULA` (`7989278424`), `SRILAKSHMI CHITTURI` (`9298908565`), `BHIMAVARAPU SIVA LAKSHMI NARAYANA RAO` (`8500598639`), `Gandham Anjaneyulu` (`8096427101`) — **10-digit phone numbers typed into Aadhaar column**
- Row `107`: `K.Shravan` → `6084268026226` (13 digits)
- Rows `124, 461`: `Kacham Sai Teja` → `46490684985` (11 digits)
- Row `217` (`MTLHD21275`): `K Sai Yash Raj` → `79736639854` (11 digits)
- Row `410` (`MTLHSD21101`): `Masaram Manjula` → `72153124858` (11 digits)
- Row `411` (`MTLHSD21102`): `Uppula Gowthami` → `33607197073` (11 digits)
- Row `544` (`MTLHSD21225`): `Aliga Srikanth` → `73962898707` (11 digits)
- Row `550` (`MTLHSD21231`): `P Raviteja (Intern) React` → `46266570649` (11 digits)
- Row `553` (`MTLHSD21234`): `chengala sri krish` → `51847746149` (11 digits)
- Row `747` (`MTLHSD21427`): `HANIMI REDDY MEKA` → `Male` (cell shifted)

---

## 7. Other Action Items for HR
1. **128 Master profiles** still have **zero** statutory IDs (no UAN, PAN, or Aadhaar across Master, PF, or Docs).
2. **27 Master profiles** have no `Employee. ID` (`emp_id`).
3. **Short-name `.xls` bank payouts** (`Santhi`, `Yugendhar`, `Ratna Babu`, `Sandeep`, `Ravali`, `Lavanya`) — confirm full employee names/Emp IDs if their bank details are still missing.
4. **11 ID Image scans** (`doc_category = 'ID_IMAGE'`) and **50 Unmapped Payslips** in `2. Raw Docs` — assign `Employee. ID`s so they can be organized into `docs/employee_docs/`.

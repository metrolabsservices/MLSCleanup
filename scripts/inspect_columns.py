import sqlite3

conn = sqlite3.connect('database/mls_employees.db')
cur = conn.cursor()

print("=== FINAL REFINED PF UNIQUE MEMBERS TABLE STATS ===")
cur.execute("PRAGMA table_info(refine_pf_unique_members);")
cols = cur.fetchall()
cur.execute("SELECT COUNT(*) FROM refine_pf_unique_members;")
total = cur.fetchone()[0]
print(f"Total Members: {total}\n")

for c in cols:
    cid, name, ctype = c[0], c[1], c[2]
    cur.execute(f"SELECT COUNT(*) FROM refine_pf_unique_members WHERE [{name}] IS NOT NULL AND TRIM(CAST([{name}] AS TEXT)) NOT IN ('', 'nan');")
    cnt = cur.fetchone()[0]
    print(f"  {cid:2d}. {name:<25} | {ctype:<8} | {cnt:4d}/{total} ({cnt/total*100:5.1f}%)")

conn.close()

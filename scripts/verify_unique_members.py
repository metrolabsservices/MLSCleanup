import sqlite3

conn = sqlite3.connect('database/mls_employees.db')
cur = conn.cursor()

print("=" * 60)
print("REFINE_PF_UNIQUE_MEMBERS FINAL INTEGRITY AUDIT")
print("=" * 60)

cur.execute("SELECT count(*) FROM refine_pf_unique_members;")
total = cur.fetchone()[0]
print(f"Total Unique Members: {total}")

cur.execute("""
    SELECT 
        CASE WHEN confirmed_exit_date IS NOT NULL THEN 'EXITED' ELSE 'ACTIVE_IN_PF' END as derived_status,
        count(*) 
    FROM refine_pf_unique_members 
    GROUP BY derived_status;
""")
for r in cur.fetchall():
    print(f"  Status {r[0]}: {r[1]}")

cur.execute("SELECT count(*) FROM refine_pf_unique_members WHERE uan IS NOT NULL;")
print(f"Verified UANs: {cur.fetchone()[0]}")

cur.execute("SELECT count(*) FROM refine_pf_unique_members WHERE pan IS NOT NULL;")
print(f"Verified PANs: {cur.fetchone()[0]}")

cur.execute("SELECT count(*) FROM refine_pf_unique_members WHERE confirmed_exit_date IS NOT NULL;")
print(f"Confirmed Relieving Dates: {cur.fetchone()[0]}")

# Duplicate checks
print("\n--- DUPLICATE CHECKS ---")
for col in ['uan', 'pan', 'aadhaar']:
    cur.execute(f"SELECT [{col}], count(*) FROM refine_pf_unique_members WHERE [{col}] IS NOT NULL AND [{col}] != '' GROUP BY [{col}] HAVING count(*) > 1;")
    dups = cur.fetchall()
    print(f"Duplicate {col.upper()}: {len(dups)}")

cur.execute("SELECT norm_name, count(*) FROM refine_pf_unique_members GROUP BY norm_name HAVING count(*) > 1;")
name_dups = cur.fetchall()
print(f"Duplicate norm_name: {len(name_dups)}")
for d in name_dups:
    cur.execute(f"SELECT cluster_key, emp_name, uan, pan FROM refine_pf_unique_members WHERE norm_name = ?", (d[0],))
    print(f"   Name '{d[0]}' ({d[1]} rows):", cur.fetchall())

conn.close()

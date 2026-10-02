import sqlite3

conn = sqlite3.connect('database/mls_employees.db')
cur = conn.cursor()

cur.execute("""
    SELECT norm_name, count(distinct uan), count(distinct pan), 
           group_concat(distinct uan), group_concat(distinct pan) 
    FROM refine_pf_all_history 
    WHERE norm_name IS NOT NULL AND norm_name != '' 
    GROUP BY norm_name 
    HAVING count(distinct uan) > 1 OR count(distinct pan) > 1;
""")
rows = cur.fetchall()
print(f"Names with conflicting statutory IDs: {len(rows)}")
for r in rows:
    print("  ", r)

conn.close()

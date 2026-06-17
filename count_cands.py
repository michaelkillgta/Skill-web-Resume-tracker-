import sqlite3

conn = sqlite3.connect("graph.db")
c = conn.cursor()
c.execute("SELECT COUNT(1) FROM candidates WHERE id LIKE 'CAND_%'")
count = c.fetchone()[0]
print(f"CAND_ candidates count: {count}")

c.execute("SELECT COUNT(1) FROM candidates")
total = c.fetchone()[0]
print(f"Total candidates count: {total}")

c.execute("SELECT id, name, email FROM candidates WHERE name = 'Ira Vora'")
rows = c.fetchall()
print("Ira Vora rows:")
for r in rows:
    print(r)
conn.close()

"""One-shot verification of 100k pool ingestion and filtering."""
import json
import os
import sqlite3
import time
import urllib.request

from src.ranker import is_honeypot, is_consulting_only
import src.db as db
import src.extractor as extractor

def main():
    print("=" * 60)
    print("POOL VERIFICATION REPORT")
    print("=" * 60)

    # 1. JSONL totals
    path = "data/candidates.jsonl"
    if not os.path.exists(path):
        path = "challenge_assets/candidates.jsonl"
    total = hp = cons = valid = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            total += 1
            c = json.loads(line)
            if is_honeypot(c)[0]:
                hp += 1
            elif is_consulting_only(c):
                cons += 1
            else:
                valid += 1

    conn = sqlite3.connect("graph.db")
    db_count = conn.execute("SELECT COUNT(*) FROM candidates").fetchone()[0]
    edge_count = conn.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
    db_ids = {r[0] for r in conn.execute("SELECT id FROM candidates")}

    # 2. Leak check
    leaked_hp = leaked_cons = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            c = json.loads(line)
            cid = c["candidate_id"]
            if cid not in db_ids:
                continue
            if is_honeypot(c)[0]:
                leaked_hp += 1
            elif is_consulting_only(c):
                leaked_cons += 1

    print(f"\n[1] INGESTION COUNTS")
    print(f"    JSONL total:        {total:,}")
    print(f"    Honeypots filtered: {hp:,}")
    print(f"    Consulting filtered:{cons:,}")
    print(f"    Valid expected:     {valid:,}")
    print(f"    In SQLite DB:       {db_count:,}")
    print(f"    Edges in DB:        {edge_count:,}")
    print(f"    Extra in DB (manual uploads): {db_count - valid}")

    print(f"\n[2] FAKE RESUME LEAK CHECK")
    print(f"    Honeypots in DB:    {leaked_hp}  {'PASS' if leaked_hp == 0 else 'FAIL'}")
    print(f"    Consulting in DB:   {leaked_cons}  {'PASS' if leaked_cons == 0 else 'FAIL'}")

    # 3. Skill coverage
    vector_skills = conn.execute(
        "SELECT id FROM nodes WHERE type='skill' AND (id LIKE '%vector%' OR id LIKE '%pinecone%' OR id LIKE '%milvus%' OR id LIKE '%faiss%' OR id LIKE '%qdrant%')"
    ).fetchall()
    py_count = conn.execute(
        "SELECT COUNT(DISTINCT source) FROM edges WHERE target='python' AND relation='possesses'"
    ).fetchone()[0]
    print(f"\n[3] GRAPH SKILL COVERAGE")
    print(f"    Vector-related skills: {len(vector_skills)} nodes")
    print(f"    Candidates with Python: {py_count:,}")

    # 4. Search test
    print(f"\n[4] SEARCH TESTS")
    for query in [
        "vector search engineer python faiss",
        "backend engineer python docker",
        "ninja app master who builds pretty mobile screens",
    ]:
        t0 = time.time()
        bp = extractor.translate_query(query)
        results = db.search_candidates_ranked(bp["roles"], bp["skills"], limit=20)
        elapsed = time.time() - t0
        status = "PASS" if len(results) > 0 else "FAIL (0 matches)"
        print(f"    Query: '{query[:50]}...'")
        print(f"      Roles: {bp['roles']}, Skills: {bp['skills']}")
        print(f"      Matches: {len(results)}, Time: {elapsed:.1f}s -> {status}")
        if results:
            print(f"      Top: {results[0]['name']} (score {results[0]['score']})")

    # 5. API test
    print(f"\n[5] API ENDPOINT TESTS")
    try:
        stats = json.loads(urllib.request.urlopen("http://127.0.0.1:8000/api/pool/stats", timeout=10).read())
        ok = stats["total_scanned"] == 100000 and stats["verified_in_db"] == db_count
        print(f"    /api/pool/stats: {'PASS' if ok else 'WARN'} (verified={stats['verified_in_db']})")
    except Exception as e:
        print(f"    /api/pool/stats: FAIL ({e})")

    try:
        t0 = time.time()
        req = urllib.request.Request(
            "http://127.0.0.1:8000/api/search",
            data=json.dumps({"query": "python backend engineer"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        r = json.loads(urllib.request.urlopen(req, timeout=90).read())
        elapsed = time.time() - t0
        ok = r.get("pool_size") == db_count and len(r.get("detailed_shortlist", [])) > 0
        print(f"    /api/search: {'PASS' if ok else 'FAIL'} ({len(r.get('detailed_shortlist',[]))} matches, {elapsed:.1f}s, graph nodes={len(r.get('graph',{}).get('nodes',[]))})")
    except Exception as e:
        print(f"    /api/search: FAIL ({e})")

    conn.close()
    print("\n" + "=" * 60)

if __name__ == "__main__":
    main()

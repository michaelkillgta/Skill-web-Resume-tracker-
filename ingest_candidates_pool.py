import os
import sys
import json
import sqlite3
import time
from src.ranker import is_honeypot, is_consulting_only

def main():
    start_time = time.time()
    candidates_file = "data/candidates.jsonl"
    if not os.path.exists(candidates_file):
        candidates_file = "challenge_assets/candidates.jsonl"
    db_path = "graph.db"
    
    if not os.path.exists(candidates_file):
        print(f"Error: Candidates file not found at {candidates_file}")
        sys.exit(1)
        
    print("Starting batch ingestion from candidates.jsonl...")
    
    # Connect directly to SQLite db
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Create tables if not exist (precaution)
    cursor.execute("CREATE TABLE IF NOT EXISTS candidates (id TEXT PRIMARY KEY, name TEXT, email TEXT, doc_content TEXT, parsed_json TEXT, reviewed INTEGER DEFAULT 0, reviewed_at TEXT)")
    cursor.execute("CREATE TABLE IF NOT EXISTS nodes (id TEXT PRIMARY KEY, type TEXT NOT NULL)")
    cursor.execute("CREATE TABLE IF NOT EXISTS edges (source TEXT, target TEXT, relation TEXT, tenure REAL DEFAULT 0, PRIMARY KEY (source, target, relation))")
    conn.commit()
    
    valid_cands_data = []
    nodes_data = set() # Set of tuples: (id, type)
    edges_data = set() # Set of tuples: (source, target, relation, tenure)
    
    scanned_count = 0
    honeypot_count = 0
    consulting_count = 0
    
    print("Screening candidate pool and preparing batch data...")
    with open(candidates_file, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            scanned_count += 1
            cand = json.loads(line)
            
            # Check honeypots
            hp_flag, _ = is_honeypot(cand)
            if hp_flag:
                honeypot_count += 1
                continue
                
            # Check consulting
            if is_consulting_only(cand):
                consulting_count += 1
                continue
                
            # Valid candidate
            cid = cand["candidate_id"]
            profile = cand.get("profile", {})
            name = profile.get("anonymized_name", f"Candidate {cid}")
            email = f"{cid.lower()}@redrob-applicant.ai"
            
            # Reconstruct resume doc_content for search
            headline = profile.get("headline", "")
            summary = profile.get("summary", "")
            doc_content = f"# {name}\n\nHeadline: {headline}\n\nSummary:\n{summary}\n\n"
            
            doc_content += "## Work Experience\n"
            roles_list = []
            for job in cand.get("career_history", []):
                title = job.get("title", "")
                company = job.get("company", "")
                duration = job.get("duration_months", 0)
                desc = job.get("description", "")
                doc_content += f"- {title} at {company} ({duration} months): {desc}\n"
                
                # Role node mapping
                role_name = title.strip().lower()
                if role_name:
                    roles_list.append({"title": role_name, "years": float(duration) / 12.0})
                    
            doc_content += "\n## Technical Skills\n"
            skills_list = []
            for s in cand.get("skills", []):
                sname = s.get("name", "")
                doc_content += f"- {sname}\n"
                skill_name = sname.strip().lower()
                if skill_name:
                    skills_list.append(skill_name)
            
            # Save candidates table data
            # parsed_json should follow the schema extracted by main.py
            parsed_data = {
                "name": name,
                "email": email,
                "roles": roles_list,
                "skills": skills_list
            }
            
            valid_cands_data.append((cid, name, email, doc_content, json.dumps(parsed_data)))
            
            # Add nodes
            nodes_data.add((cid, "candidate"))
            for r in roles_list:
                nodes_data.add((r["title"], "role"))
                edges_data.add((cid, r["title"], "worked_as", r["years"]))
            for sname in skills_list:
                nodes_data.add((sname, "skill"))
                edges_data.add((cid, sname, "possesses", 0.0))
                
            if scanned_count % 20000 == 0:
                print(f"  Processed {scanned_count} lines...")
                
    print(f"Finished processing candidates. Scanned: {scanned_count}, Honeypots: {honeypot_count}, Consulting: {consulting_count}, Valid: {len(valid_cands_data)}")
    
    stats_path = os.path.join(os.path.dirname(db_path), "data", "pool_stats.json")
    os.makedirs(os.path.dirname(stats_path), exist_ok=True)
    with open(stats_path, "w", encoding="utf-8") as sf:
        json.dump({
            "total_scanned": scanned_count,
            "verified": len(valid_cands_data),
            "honeypots_removed": honeypot_count,
            "consulting_removed": consulting_count,
            "fake_removed": honeypot_count + consulting_count,
        }, sf)
    
    print("Writing valid candidate batch data to SQLite...")
    
    # SQLite transactions batch insertion
    try:
        # 1. Insert candidates
        cursor.executemany(
            "INSERT OR REPLACE INTO candidates (id, name, email, doc_content, parsed_json, reviewed, reviewed_at) VALUES (?, ?, ?, ?, ?, 0, NULL)",
            valid_cands_data
        )
        
        # 2. Insert nodes
        cursor.executemany(
            "INSERT OR IGNORE INTO nodes (id, type) VALUES (?, ?)",
            list(nodes_data)
        )
        
        # 3. Insert edges
        cursor.executemany(
            "INSERT OR IGNORE INTO edges (source, target, relation, tenure) VALUES (?, ?, ?, ?)",
            list(edges_data)
        )
        
        conn.commit()
        print("SQLite transaction committed successfully.")
    except Exception as e:
        conn.rollback()
        print(f"Error during SQLite batch insertion: {e}")
        sys.exit(1)
    finally:
        conn.close()
        
    elapsed = time.time() - start_time
    print(f"Batch ingestion completed successfully in {elapsed:.2f} seconds.")

if __name__ == "__main__":
    main()

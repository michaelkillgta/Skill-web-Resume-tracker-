import sqlite3
import json
import os
import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "graph.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initializes SQLite tables representing candidate records and graph nodes/edges."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Create candidates table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS candidates (
            id TEXT PRIMARY KEY,
            name TEXT,
            email TEXT,
            doc_content TEXT,
            parsed_json TEXT,
            reviewed INTEGER DEFAULT 0,
            reviewed_at TEXT
        )
    """)
    
    # Try adding columns to existing databases for compatibility
    try:
        cursor.execute("ALTER TABLE candidates ADD COLUMN reviewed INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass
        
    try:
        cursor.execute("ALTER TABLE candidates ADD COLUMN reviewed_at TEXT")
    except sqlite3.OperationalError:
        pass
    
    # Create nodes table (skills, roles, etc.)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS nodes (
            id TEXT PRIMARY KEY,
            type TEXT NOT NULL -- 'candidate', 'role', 'skill'
        )
    """)
    
    # Create edges table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS edges (
            source TEXT,
            target TEXT,
            relation TEXT, -- 'worked_as', 'possesses'
            tenure REAL DEFAULT 0, -- years of experience (used for worked_as)
            PRIMARY KEY (source, target, relation),
            FOREIGN KEY (source) REFERENCES nodes(id) ON DELETE CASCADE,
            FOREIGN KEY (target) REFERENCES nodes(id) ON DELETE CASCADE
        )
    """)
    
    conn.commit()
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_edges_source ON edges(source)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_edges_target ON edges(target)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_edges_relation ON edges(relation)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_nodes_type ON nodes(type)")
    conn.commit()
    conn.close()

def save_candidate_graph(candidate_id: str, name: str, email: str, doc_content: str, parsed_json_str: str, roles: list, skills: list):
    """Saves candidate details and graph relationships into SQLite."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Save candidate profile (keep existing reviewed status if updating)
        cursor.execute(
            "SELECT reviewed, reviewed_at FROM candidates WHERE id = ?",
            (candidate_id,)
        )
        existing = cursor.fetchone()
        reviewed = existing["reviewed"] if existing else 0
        reviewed_at = existing["reviewed_at"] if existing else None

        cursor.execute(
            "INSERT OR REPLACE INTO candidates (id, name, email, doc_content, parsed_json, reviewed, reviewed_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (candidate_id, name, email, doc_content, parsed_json_str, reviewed, reviewed_at)
        )
        
        # Save candidate node in nodes table
        cursor.execute("INSERT OR REPLACE INTO nodes (id, type) VALUES (?, ?)", (candidate_id, "candidate"))
        
        # Insert role nodes and connections
        for role in roles:
            role_title = role.get("title", "").strip().lower()
            if not role_title:
                continue
            tenure = role.get("years", 0.0)
            cursor.execute("INSERT OR REPLACE INTO nodes (id, type) VALUES (?, ?)", (role_title, "role"))
            cursor.execute(
                "INSERT OR REPLACE INTO edges (source, target, relation, tenure) VALUES (?, ?, ?, ?)",
                (candidate_id, role_title, "worked_as", tenure)
            )
            
        # Insert skill nodes and connections
        for skill in skills:
            skill_name = skill.strip().lower()
            if not skill_name:
                continue
            cursor.execute("INSERT OR REPLACE INTO nodes (id, type) VALUES (?, ?)", (skill_name, "skill"))
            cursor.execute(
                "INSERT OR REPLACE INTO edges (source, target, relation, tenure) VALUES (?, ?, ?, ?)",
                (candidate_id, skill_name, "possesses", 0.0)
            )
            
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def load_graph_data():
    """Loads all nodes and edges from SQLite database."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT id, type FROM nodes")
    nodes = [dict(row) for row in cursor.fetchall()]
    
    cursor.execute("SELECT source, target, relation, tenure FROM edges")
    edges = [dict(row) for row in cursor.fetchall()]
    
    conn.close()
    return nodes, edges

def get_all_candidates(limit: int = 150, offset: int = 0):
    """Retrieves all candidates profiles from SQLite database, sorted by rowid DESC."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, name, email, doc_content, parsed_json, reviewed, reviewed_at FROM candidates ORDER BY rowid DESC LIMIT ? OFFSET ?",
        (limit, offset)
    )
    candidates = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return candidates

def get_candidate_by_id(candidate_id: str):
    """Retrieves a single candidate profile from SQLite by ID."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, email, doc_content, parsed_json, reviewed, reviewed_at FROM candidates WHERE id = ?", (candidate_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None

def toggle_candidate_review(candidate_id: str, is_reviewed: bool):
    """Updates the review status and timestamp for a candidate."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    reviewed_val = 1 if is_reviewed else 0
    reviewed_at_val = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S") if is_reviewed else None
    
    cursor.execute(
        "UPDATE candidates SET reviewed = ?, reviewed_at = ? WHERE id = ?",
        (reviewed_val, reviewed_at_val, candidate_id)
    )
    conn.commit()
    conn.close()

def reset_database():
    """Wipes all tables in the database."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM edges")
    cursor.execute("DELETE FROM nodes")
    cursor.execute("DELETE FROM candidates")
    conn.commit()
    conn.close()

def get_candidate_count():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM candidates")
    count = cursor.fetchone()[0]
    conn.close()
    return count

def get_candidate_metadata_map():
    """Lightweight map of all candidate id -> name/email/reviewed for graph hydration."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, email, reviewed, reviewed_at FROM candidates")
    result = {row["id"]: dict(row) for row in cursor.fetchall()}
    conn.close()
    return result

def search_candidates_ranked(target_roles: list, target_skills: list, limit: int = 100):
    """
    SQL-backed candidate ranking — only loads matching edges, not the full graph.
    """
    roles_lower = [r.lower().strip() for r in target_roles if r.strip()]
    skills_lower = [s.lower().strip() for s in target_skills if s.strip()]
    if not roles_lower and not skills_lower:
        return []

    conn = get_db_connection()
    cursor = conn.cursor()
    scores: dict = {}

    if skills_lower:
        ph = ",".join("?" * len(skills_lower))
        cursor.execute(
            f"""
            SELECT e.source, e.target, c.name, c.email, c.reviewed
            FROM edges e
            INNER JOIN candidates c ON c.id = e.source
            WHERE e.relation = 'possesses' AND e.target IN ({ph})
            """,
            skills_lower,
        )
        for row in cursor.fetchall():
            cid = row["source"]
            entry = scores.setdefault(cid, {
                "candidate_id": cid,
                "score": 0.0,
                "matched_roles": [],
                "matched_skills": [],
                "name": row["name"] or cid,
                "email": row["email"] or "unknown@domain.com",
                "reviewed": row["reviewed"] or 0,
            })
            entry["score"] += 5
            skill_label = row["target"].title() if len(row["target"]) > 3 else row["target"].upper()
            if skill_label not in entry["matched_skills"]:
                entry["matched_skills"].append(skill_label)

    if roles_lower:
        cursor.execute(
            """
            SELECT e.source, e.target, e.tenure, c.name, c.email, c.reviewed
            FROM edges e
            INNER JOIN candidates c ON c.id = e.source
            WHERE e.relation = 'worked_as'
            """
        )
        for row in cursor.fetchall():
            neighbor = row["target"]
            role_matched = neighbor in roles_lower
            if not role_matched:
                for r in roles_lower:
                    if r in neighbor or neighbor in r:
                        role_matched = True
                        break
            if not role_matched:
                continue
            cid = row["source"]
            tenure = row["tenure"] or 0.0
            entry = scores.setdefault(cid, {
                "candidate_id": cid,
                "score": 0.0,
                "matched_roles": [],
                "matched_skills": [],
                "name": row["name"] or cid,
                "email": row["email"] or "unknown@domain.com",
                "reviewed": row["reviewed"] or 0,
            })
            entry["score"] += 10 + tenure
            entry["matched_roles"].append({"title": neighbor.title(), "years": round(float(tenure), 1)})

    conn.close()

    results = []
    for entry in scores.values():
        entry["score"] = round(entry["score"], 1)
        results.append(entry)
    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:limit]

def build_subgraph_for_candidates(candidate_ids: list):
    """Build D3-ready nodes/links for a set of candidate IDs."""
    if not candidate_ids:
        return {"nodes": [], "links": []}

    id_set = set(candidate_ids)
    conn = get_db_connection()
    cursor = conn.cursor()

    placeholders = ",".join("?" * len(candidate_ids))
    cursor.execute(
        f"SELECT id, name, email, reviewed, reviewed_at FROM candidates WHERE id IN ({placeholders})",
        candidate_ids,
    )
    cand_meta = {row["id"]: dict(row) for row in cursor.fetchall()}

    cursor.execute(
        f"SELECT source, target, relation, tenure FROM edges WHERE source IN ({placeholders})",
        candidate_ids,
    )
    edges = [dict(row) for row in cursor.fetchall()]
    conn.close()

    allowed_nodes = set(id_set)
    links = []
    for edge in edges:
        allowed_nodes.add(edge["target"])
        links.append({
            "source": edge["source"],
            "target": edge["target"],
            "relation": edge["relation"],
            "tenure": edge["tenure"] or 0.0,
        })

    cursor2_conn = get_db_connection()
    cursor2 = cursor2_conn.cursor()
    node_ids = list(allowed_nodes)
    ph2 = ",".join("?" * len(node_ids))
    cursor2.execute(f"SELECT id, type FROM nodes WHERE id IN ({ph2})", node_ids)
    node_types = {row["id"]: row["type"] for row in cursor2.fetchall()}
    cursor2_conn.close()

    nodes = []
    for nid in allowed_nodes:
        ntype = node_types.get(nid, "unknown")
        if ntype == "candidate" and nid in cand_meta:
            meta = cand_meta[nid]
            nodes.append({
                "id": nid,
                "type": "candidate",
                "label": meta.get("name", nid),
                "reviewed": meta.get("reviewed", 0),
                "reviewed_at": meta.get("reviewed_at"),
            })
        elif ntype == "role":
            nodes.append({"id": nid, "type": "role", "label": nid.title(), "reviewed": 0, "reviewed_at": None})
        elif ntype == "skill":
            nodes.append({"id": nid, "type": "skill", "label": nid.title() if len(nid) > 3 else nid.upper(), "reviewed": 0, "reviewed_at": None})
        else:
            nodes.append({"id": nid, "type": ntype, "label": nid, "reviewed": 0, "reviewed_at": None})

    return {"nodes": nodes, "links": links}

MASS_GRAPH_DISPLAY_CAP = 2000

def build_all_candidates_graph(display_cap: int = MASS_GRAPH_DISPLAY_CAP):
    """
    Lightweight overview of the full pool — evenly samples candidates so RAM stays low.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM candidates")
    total = cursor.fetchone()[0]
    if total == 0:
        conn.close()
        return {"nodes": [], "links": [], "total": 0, "displayed": 0}

    if total <= display_cap:
        cursor.execute(
            "SELECT id, name, reviewed, reviewed_at FROM candidates ORDER BY id ASC"
        )
    else:
        stride = max(1, total // display_cap)
        cursor.execute(
            """
            SELECT id, name, reviewed, reviewed_at FROM candidates
            WHERE (rowid % ?) = 0
            ORDER BY id ASC
            LIMIT ?
            """,
            (stride, display_cap),
        )
    nodes = [
        {
            "id": row["id"],
            "type": "candidate",
            "label": row["name"] or row["id"],
            "reviewed": row["reviewed"] or 0,
            "reviewed_at": row["reviewed_at"],
        }
        for row in cursor.fetchall()
    ]
    conn.close()
    return {"nodes": nodes, "links": [], "total": total, "displayed": len(nodes)}

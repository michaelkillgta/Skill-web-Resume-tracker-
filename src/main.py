import os
import sys
import subprocess
from dotenv import load_dotenv
load_dotenv()  # Load environmental variables from .env file

import uuid
import shutil
import json
import time
import hashlib
import networkx as nx
import re
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import httpx
from threading import Thread

# Watchdog imports
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

import src.db as db
from src.ingestion import CandidateIngestor
import src.extractor as extractor
import src.orchestrator as orchestrator
import src.graph_engine as ge

# Initialize FastAPI App
app = FastAPI(title="Candidate Discovery RAG System Backend")

# Setup CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global instances
ingestor = CandidateIngestor()
global_graph = nx.DiGraph()
observer = None
_USE_SQL_GRAPH = False
_SQL_GRAPH_THRESHOLD = 1000

POOL_STATS_CACHE_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "pool_stats.json")

# Setup Folders
UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "resumes")
WATCH_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "watch_folder")

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(WATCH_DIR, exist_ok=True)

def sync_graph_from_db(force: bool = False):
    """Reloads SQLite into NetworkX. Skipped for large pools to save RAM (SQL mode)."""
    global _USE_SQL_GRAPH
    count = db.get_candidate_count()
    if count > _SQL_GRAPH_THRESHOLD and not force:
        _USE_SQL_GRAPH = True
        global_graph.clear()
        ingestor.graph = global_graph
        print(f"[Graph Sync] SQL-only mode ({count:,} candidates — NetworkX skipped to save RAM)")
        return

    _USE_SQL_GRAPH = False
    global_graph.clear()
    nodes, edges = db.load_graph_data()
    cand_details = db.get_candidate_metadata_map()
    
    # 1. Add all nodes
    for node in nodes:
        node_id = node["id"]
        node_type = node["type"]
        attrs = {"type": node_type}
        
        # Hydrate candidate metadata
        if node_type == "candidate" and node_id in cand_details:
            attrs["name"] = cand_details[node_id]["name"]
            attrs["email"] = cand_details[node_id]["email"]
            attrs["reviewed"] = cand_details[node_id].get("reviewed", 0)
            attrs["reviewed_at"] = cand_details[node_id].get("reviewed_at", None)
            
        global_graph.add_node(node_id, **attrs)
        
    # 2. Add all edges
    for edge in edges:
        global_graph.add_edge(
            edge["source"],
            edge["target"],
            relation=edge["relation"],
            tenure=edge["tenure"]
        )
    
    # Sync the ingestor's internal graph reference
    ingestor.graph = global_graph
    print(f"[Graph Sync] NetworkX graph updated: {len(global_graph.nodes)} nodes, {len(global_graph.edges)} edges.")

# ----------------------------------------------------
# WATCHDOG FILE SYSTEM WORKER
# ----------------------------------------------------
def validate_candidate_ingestion(extracted: dict, raw_text: str) -> tuple[bool, str]:
    """
    Validates the parsed candidate profile before saving it to the SQLite Graph DB.
    Checks for honeypot anomalies and consulting-only backgrounds.
    Returns: (is_valid, error_reason)
    """
    raw_text_lower = raw_text.lower()
    
    # 1. Experience vs Title check
    roles = extracted.get("roles") or []
    total_exp = sum(float(r.get("years", 0.0)) for r in roles)
    
    # Check if any title contains leadership terms
    leadership_words = ['lead', 'principal', 'director', 'vp', 'chief', 'cto', 'architect', 'founder', 'co-founder']
    for r in roles:
        title = r.get("title", "").lower()
        if total_exp < 3.0 and any(w in title for w in leadership_words):
            return False, f"Flagged: Experience-Title Mismatch (Claimed leadership title '{title}' with only {total_exp:.1f} years experience)."
            
    # 2. IT Consulting Only check
    from src.ranker import CONSULTING_FIRMS
    has_consulting = False
    consulting_matches = []
    for firm in CONSULTING_FIRMS:
        if firm in raw_text_lower:
            has_consulting = True
            consulting_matches.append(firm.upper())
            
    if has_consulting:
        product_keywords = ['product company', 'saas', 'startup', 'cred', 'mad street den', 'yellow.ai', 'swiggy', 'zomato', 'paytm', 'flipkart']
        has_product_proof = any(w in raw_text_lower for w in product_keywords)
        if not has_product_proof:
            return False, f"Flagged: IT Consulting services-only background (Mentions {', '.join(consulting_matches)})."

    # 3. Keyword stuffing check
    skills = extracted.get("skills") or []
    if len(skills) >= 15 and total_exp < 1.5:
        return False, f"Flagged: Keyword stuffing anomaly (Claimed {len(skills)} skills with only {total_exp:.1f} years total experience)."

    # 4. Notice Period check on raw text
    notice_match = re.search(r'\bnotice\s*(?:period)?\s*(?:of)?\s*:?\s*(\d+)\s*(days?|months?|yrs?|years?)\b', raw_text_lower)
    if not notice_match:
        notice_match = re.search(r'\b(\d+)\s*(days?|months?|yrs?|years?)\s*notice\b', raw_text_lower)
    if notice_match:
        try:
            val = int(notice_match.group(1))
            unit = notice_match.group(2)
            days = val
            if 'month' in unit:
                days = val * 30
            elif 'yr' in unit or 'year' in unit:
                days = val * 365
                
            if days > 180 or days < 0:
                return False, f"Flagged: Invalid Notice Period ({days} days) - exceeds professional standards."
        except Exception:
            pass

    # 5. Expected salary range check on raw text
    salary_match = re.search(r'(?:expected\s+)?salary\s*(?:expectation)?\s*:?\s*(?:inr|rs\.?)?\s*(\d+)\s*(?:-|to)\s*(\d+)\s*(?:lpa|lakhs?)\b', raw_text_lower)
    if salary_match:
        try:
            min_sal = int(salary_match.group(1))
            max_sal = int(salary_match.group(2))
            if min_sal < 0 or max_sal < 0 or max_sal < min_sal:
                return False, f"Flagged: Invalid Expected Salary Range ({min_sal} - {max_sal} LPA)."
        except Exception:
            pass

    # 6. Impossible skill duration check
    from src.extractor import FALLBACK_SKILLS
    for skill in FALLBACK_SKILLS:
        pattern = r'\b' + re.escape(skill) + r'\b.*?\b(\d+)\+?\s*years?\s*(?:of\s*)?experience\b'
        skill_dur_match = re.search(pattern, raw_text_lower, re.DOTALL)
        if not skill_dur_match:
            pattern2 = r'\b(\d+)\+?\s*years?\s*(?:of\s*)?' + re.escape(skill) + r'\b'
            skill_dur_match = re.search(pattern2, raw_text_lower)
        if skill_dur_match:
            try:
                duration_yrs = float(skill_dur_match.group(1))
                if duration_yrs > total_exp + 1.0:
                    return False, f"Flagged: Impossible Skill Duration (Claimed {duration_yrs:.1f} years of {skill.upper()} experience with only {total_exp:.1f} years total experience)."
            except Exception:
                pass

    # 7. Time-travel experience check
    time_travel_matches = re.findall(r'\b([a-zA-Z0-9\s]+)\s+(19\d{2}|20\d{2})\b.*?\b(19\d{2}|20\d{2})\s*(?:-|to)\s*(19\d{2}|20\d{2}|present)\b', raw_text_lower, re.DOTALL)
    for match in time_travel_matches:
        try:
            company_name, founded_year, start_year, end_year = match
            fy = int(founded_year)
            sy = int(start_year)
            if sy < fy and fy >= 1990 and sy >= 1990:
                return False, f"Flagged: Time-travel Experience anomaly (Worked at '{company_name.strip()} {founded_year}' starting in {start_year} before it was founded in {founded_year})."
        except Exception:
            pass
        
    return True, ""

def ingest_file_path(file_path: str):
    """Parses, extracts, and registers a resume from a local file path."""
    filename = os.path.basename(file_path)
    if not filename.lower().endswith(".pdf"):
        return
        
    # Standardize candidate ID based on filename hash to prevent duplication on multiple edits
    file_hash = hashlib.md5(filename.encode("utf-8")).hexdigest()[:10]
    candidate_id = f"cand_{file_hash}"
    
    print(f"[Watchdog] Starting ingestion for candidate ID {candidate_id} from {filename}...")
    
    # 1. Parse PDF
    try:
        raw_markdown = ingestor.parse_resume(file_path)
    except Exception as e:
        print(f"[Watchdog Error] Failed to parse layout for {filename}: {e}")
        return
        
    # 2. Extract structured data
    try:
        extracted = extractor.extract_candidate_data(raw_markdown)
    except Exception as e:
        extracted = extractor.extract_candidate_data_heuristic(raw_markdown)
        
    name = extracted.get("name")
    if not name or name == "Unknown Candidate":
        name = os.path.splitext(filename)[0].replace("_", " ").replace("-", " ").title()
        extracted["name"] = name
        
    # Run gatekeeping checks (Rule filters)
    is_valid, reason = validate_candidate_ingestion(extracted, raw_markdown)
    if not is_valid:
        print(f"[Watchdog Blocked] Ingestion rejected for {filename}: {reason}")
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except:
                pass
        return
        
    # 3. Store in SQLite & Sync Graph
    try:
        ingestor.build_candidate_nodes(
            candidate_id=candidate_id,
            extracted_json=extracted,
            name=name,
            email=extracted.get("email", "unknown@domain.com"),
            raw_markdown=raw_markdown
        )
        sync_graph_from_db()
        print(f"[Watchdog] Ingestion completed successfully for: {name}")
    except Exception as e:
        print(f"[Watchdog Error] Failed to register in SQLite: {e}")

class ResumeFolderHandler(FileSystemEventHandler):
    def __init__(self, process_callback):
        self.process_callback = process_callback
        self.last_processed = {}

    def on_created(self, event):
        if not event.is_directory and event.src_path.lower().endswith(".pdf"):
            # Prevent double ingestion triggers by checking modify throttle
            now = time.time()
            if event.src_path in self.last_processed and now - self.last_processed[event.src_path] < 2.0:
                return
            self.last_processed[event.src_path] = now
            
            print(f"[Watchdog] New file created: {event.src_path}")
            # Tiny sleep to ensure write finishes
            time.sleep(1.5)
            self.process_callback(event.src_path)

    def on_modified(self, event):
        if not event.is_directory and event.src_path.lower().endswith(".pdf"):
            now = time.time()
            if event.src_path in self.last_processed and now - self.last_processed[event.src_path] < 2.0:
                return
            self.last_processed[event.src_path] = now
            
            print(f"[Watchdog] File modified: {event.src_path}")
            time.sleep(1.5)
            self.process_callback(event.src_path)

# ----------------------------------------------------
# GMAIL SYNCHRONIZER LOGIC
# ----------------------------------------------------
def run_real_gmail_sync():
    import imaplib
    import email
    from email.header import decode_header

    gmail_user = os.getenv("GMAIL_USER")
    gmail_pass = os.getenv("GMAIL_APP_PASSWORD")
    if not gmail_user or not gmail_pass:
        return False, "Gmail credentials missing in .env"
        
    try:
        mail = imaplib.IMAP4_SSL("imap.gmail.com")
        mail.login(gmail_user, gmail_pass)
        mail.select("inbox")
        
        status, messages = mail.search(None, '(UNSEEN SUBJECT "resume")')
        email_ids = messages[0].split()
        
        ingested_count = 0
        for mail_id in email_ids:
            res, msg_data = mail.fetch(mail_id, "(RFC822)")
            for response_part in msg_data:
                if isinstance(response_part, tuple):
                    msg = email.message_from_bytes(response_part[1])
                    for part in msg.walk():
                        if part.get_content_maintype() == "multipart":
                            continue
                        if part.get("Content-Disposition") is None:
                            continue
                            
                        filename = part.get_filename()
                        if filename and filename.lower().endswith(".pdf"):
                            # Save to watch folder to trigger watchdog
                            filepath = os.path.join(WATCH_DIR, filename)
                            with open(filepath, "wb") as f:
                                f.write(part.get_payload(decode=True))
                            ingested_count += 1
                            
        mail.logout()
        return True, f"Checked inbox. Ingested {ingested_count} resumes from attachments."
    except Exception as e:
        return False, f"Gmail IMAP connection failed: {e}"

def run_mock_gmail_sync():
    mock_candidates = [
        {
            "filename": "email_john_doe_frontend.pdf",
            "name": "John Doe",
            "email": "john.doe.gmail@sync.com",
            "summary": "Creative frontend engineer with experience building web experiences.",
            "work": [{"title": "Frontend Developer", "company": "TechStart Inc", "years": 2.0, "description": "Developed React landing pages and integrated UI designs."}],
            "skills": ["Javascript", "React", "HTML", "CSS", "Tailwind"]
        },
        {
            "filename": "email_emily_smith_devops.pdf",
            "name": "Emily Smith",
            "email": "emily.devops.gmail@sync.com",
            "summary": "Infrastructure architect and devops specialist focusing on Kubernetes and AWS deployments.",
            "work": [{"title": "DevOps Engineer", "company": "CloudCloud Co", "years": 4.0, "description": "Maintained Kubernetes clusters and setup CI/CD pipelines."}],
            "skills": ["Docker", "Kubernetes", "AWS", "CI/CD", "Git"]
        }
    ]
    
    import create_mock_resumes as pdf_gen
    ingested = []
    
    for mc in mock_candidates:
        file_path = os.path.join(WATCH_DIR, mc["filename"])
        if not os.path.exists(file_path):
            pdf_gen.generate_pdf(
                file_path,
                mc["name"],
                mc["email"],
                mc["summary"],
                mc["work"],
                mc["skills"]
            )
            ingested.append(mc["name"])
            
    if ingested:
        return True, f"Simulated Gmail sync: Found {len(ingested)} new resume attachments from emails: {', '.join(ingested)}."
    else:
        return True, "Simulated Gmail sync: No new emails found (mock files already synced)."

# ----------------------------------------------------
# APPLICATION LIFECYCLE
# ----------------------------------------------------
@app.on_event("startup")
def startup_event():
    global observer
    db.init_db()
    # Fast startup: large pools use SQL only (no 700k-edge NetworkX load)
    sync_graph_from_db()
    
    # Run observer watchdog thread
    event_handler = ResumeFolderHandler(ingest_file_path)
    observer = Observer()
    observer.schedule(event_handler, path=WATCH_DIR, recursive=False)
    observer.start()
    print(f"[Watchdog] Observational directory watcher active on: {WATCH_DIR}")

@app.on_event("shutdown")
def shutdown_event():
    global observer
    if observer:
        observer.stop()
        observer.join()
        print("[Watchdog] Observer thread joined.")

# ----------------------------------------------------
# FastAPI ROUTING ENDPOINTS
# ----------------------------------------------------
class SearchQuery(BaseModel):
    query: str
    limit: int = 100

@app.post("/api/search")
def search_candidates(data: SearchQuery):
    if not data.query or not data.query.strip():
        raise HTTPException(status_code=400, detail="Search query cannot be empty")
    result_str = orchestrator.execute_agentic_search_pipeline(
        data.query, global_graph, graph_limit=min(data.limit, 500)
    )
    return json.loads(result_str)

@app.get("/api/pool/stats")
def get_pool_stats():
    """Returns pool statistics (cached — does not rescan JSONL every request)."""
    verified_count = db.get_candidate_count()

    total_scanned = 0
    fake_removed = 0
    honeypots_removed = pool_ingest_state.get("honeypots_removed", 0)
    consulting_removed = pool_ingest_state.get("consulting_removed", 0)

    if os.path.exists(POOL_STATS_CACHE_PATH):
        try:
            with open(POOL_STATS_CACHE_PATH, "r", encoding="utf-8") as f:
                cached = json.load(f)
            total_scanned = cached.get("total_scanned", 0)
            honeypots_removed = cached.get("honeypots_removed", honeypots_removed)
            consulting_removed = cached.get("consulting_removed", consulting_removed)
            fake_removed = cached.get("fake_removed", max(0, total_scanned - verified_count))
        except Exception:
            pass

    if total_scanned == 0 and verified_count > 0:
        total_scanned = verified_count + honeypots_removed + consulting_removed
        fake_removed = honeypots_removed + consulting_removed

    return {
        "total_scanned": total_scanned,
        "verified_in_db": verified_count,
        "fake_removed": fake_removed or max(0, total_scanned - verified_count),
        "consulting_removed": consulting_removed,
        "honeypots_removed": honeypots_removed,
        "ingest_status": pool_ingest_state.get("status", "idle"),
        "ingest_logs": pool_ingest_state.get("logs", ""),
    }

pool_ingest_state = {"status": "idle", "logs": "", "honeypots_removed": 0, "consulting_removed": 0}

def _run_pool_ingestion():
    global pool_ingest_state
    pool_ingest_state["status"] = "running"
    pool_ingest_state["logs"] = "[SYSTEM] Starting 100k candidate pool ingestion...\n"
    try:
        script = os.path.join(os.path.dirname(os.path.dirname(__file__)), "ingest_candidates_pool.py")
        proc = subprocess.run(
            [sys.executable, script],
            capture_output=True, text=True, timeout=600,
            cwd=os.path.dirname(os.path.dirname(__file__)),
        )
        pool_ingest_state["logs"] += proc.stdout or ""
        if proc.stderr:
            pool_ingest_state["logs"] += proc.stderr
        if proc.returncode != 0:
            pool_ingest_state["status"] = "failed"
            return
        # Parse stats from output
        for line in (proc.stdout or "").splitlines():
            if "Honeypots:" in line:
                try:
                    pool_ingest_state["honeypots_removed"] = int(line.split("Honeypots:")[1].split(",")[0].strip())
                    pool_ingest_state["consulting_removed"] = int(line.split("Consulting:")[1].split(",")[0].strip())
                except Exception:
                    pass
        pool_ingest_state["status"] = "completed"
        pool_ingest_state["logs"] += "\n[SYSTEM] Pool stats cached. Using SQL mode (no full graph reload).\n"
        sync_graph_from_db()
        pool_ingest_state["logs"] += f"[SYSTEM] Done. {db.get_candidate_count():,} verified candidates in database.\n"
    except Exception as e:
        pool_ingest_state["status"] = "failed"
        pool_ingest_state["logs"] += f"\n[ERROR] {e}\n"

@app.post("/api/pool/ingest")
def ingest_candidate_pool():
    if pool_ingest_state["status"] == "running":
        raise HTTPException(status_code=409, detail="Pool ingestion already in progress")
    Thread(target=_run_pool_ingestion, daemon=True).start()
    return {"status": "started", "message": "Ingesting 100k candidate pool (fake resumes will be filtered out)"}

SHOW_ALL_QUERIES = {"", "all", "*", "everyone", "show all", "show everyone", "everyone"}

def is_show_all_query(query: str) -> bool:
    return query.strip().lower() in SHOW_ALL_QUERIES

@app.get("/api/graph")
def get_graph(limit: int = 10000, query: str = ""):
    """Return graph subgraph. Empty/all = every verified candidate; otherwise keyword filter."""
    pool_size = db.get_candidate_count()
    q = query.strip()

    if is_show_all_query(q):
        if pool_size > 0:
            subgraph = db.build_all_candidates_graph()
            total = subgraph.pop("total", len(subgraph["nodes"]))
            displayed = subgraph.pop("displayed", len(subgraph["nodes"]))
            return {
                **subgraph,
                "meta": {
                    "pool_size": pool_size,
                    "matches": total,
                    "displayed": displayed,
                    "query": "",
                    "mode": "mass",
                    "sampled": displayed < total,
                    "message": (
                        f"Overview: {displayed:,} of {total:,} verified candidates"
                        if displayed < total
                        else f"Showing all {total:,} verified candidates"
                    ),
                },
            }

    if q:
        blueprint = extractor.translate_query_heuristic(q)
        roles = blueprint.get("roles", [])
        skills = blueprint.get("skills", [])
        graph_limit = min(limit, 200)
        if pool_size > 500:
            matches = db.search_candidates_ranked(roles, skills, limit=graph_limit)
        else:
            detailed = ge.rank_candidates_detailed(global_graph, roles, skills)
            matches = detailed[:graph_limit]
        top_ids = [m["candidate_id"] for m in matches]
        subgraph = db.build_subgraph_for_candidates(top_ids)
        return {
            **subgraph,
            "meta": {
                "pool_size": pool_size,
                "matches": len(matches),
                "query": q,
                "mode": "filtered",
                "roles": roles,
                "skills": skills,
            },
        }

    # Small pool fallback sample
    candidate_nodes = [node for node, data in global_graph.nodes(data=True) if data.get("type") == "candidate"]
    reviewed_cands = [c for c in candidate_nodes if global_graph.nodes[c].get("reviewed", 0) == 1]
    other_cands = [c for c in candidate_nodes if global_graph.nodes[c].get("reviewed", 0) != 1]
    selected_cands = set(reviewed_cands + other_cands[:limit])
    
    allowed_nodes = set(selected_cands)
    links_to_return = []
    
    for u, v, data in global_graph.edges(data=True):
        if u in selected_cands or v in selected_cands:
            allowed_nodes.add(u)
            allowed_nodes.add(v)
            links_to_return.append({
                "source": u,
                "target": v,
                "relation": data.get("relation", "connected"),
                "tenure": data.get("tenure", 0.0)
            })
            
    nodes_to_return = []
    for node in allowed_nodes:
        if node in global_graph.nodes:
            data = global_graph.nodes[node]
            nodes_to_return.append({
                "id": node,
                "type": data.get("type", "unknown"),
                "label": data.get("name", node.title() if len(node) > 3 else node.upper()),
                "reviewed": data.get("reviewed", 0),
                "reviewed_at": data.get("reviewed_at", None)
            })

    pool_size = db.get_candidate_count()
    return {
        "nodes": nodes_to_return,
        "links": links_to_return,
        "meta": {
            "pool_size": pool_size,
            "matches": len(selected_cands),
            "query": "",
            "message": "",
        }
    }

@app.post("/api/upload")
async def upload_resume(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF resumes are supported")
        
    candidate_id = f"cand_{uuid.uuid4().hex[:10]}"
    file_path = os.path.join(UPLOAD_DIR, f"{candidate_id}_{file.filename}")
    
    # Save file to disk
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save file: {str(e)}")
        
    # Ingest file directly
    try:
        raw_markdown = ingestor.parse_resume(file_path)
        extracted = extractor.extract_candidate_data(raw_markdown)
        name = extracted.get("name")
        if not name or name == "Unknown Candidate":
            name = os.path.splitext(file.filename)[0].replace("_", " ").replace("-", " ").title()
            extracted["name"] = name
            
        # Run gatekeeping checks (Rule filters)
        is_valid, reason = validate_candidate_ingestion(extracted, raw_markdown)
        if not is_valid:
            if os.path.exists(file_path):
                os.remove(file_path)
            raise HTTPException(status_code=400, detail=reason)
            
        ingestor.build_candidate_nodes(
            candidate_id=candidate_id,
            extracted_json=extracted,
            name=name,
            email=extracted.get("email", "unknown@domain.com"),
            raw_markdown=raw_markdown
        )
        sync_graph_from_db()
    except HTTPException:
        raise
    except Exception as e:
        if os.path.exists(file_path):
            os.remove(file_path)
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {str(e)}")
        
    return {
        "status": "success",
        "candidate_id": candidate_id,
        "extracted_data": extracted
    }

@app.get("/api/candidates/{candidate_id}")
def get_candidate_by_id(candidate_id: str):
    conn = db.get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, name, email, doc_content, parsed_json, reviewed, reviewed_at FROM candidates WHERE id = ?",
        (candidate_id,),
    )
    row = cursor.fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Candidate not found")
    c = dict(row)
    try:
        parsed = json.loads(c["parsed_json"])
    except Exception:
        parsed = {}
    return {
        "id": c["id"],
        "name": c["name"],
        "email": c["email"],
        "doc_content": c["doc_content"],
        "reviewed": c["reviewed"],
        "reviewed_at": c["reviewed_at"],
        "parsed_data": parsed,
    }

@app.get("/api/candidates")
def get_candidates(limit: int = 150, offset: int = 0):
    candidates = db.get_all_candidates(limit=limit, offset=offset)
    results = []
    for c in candidates:
        try:
            parsed = json.loads(c["parsed_json"])
        except:
            parsed = {}
        results.append({
            "id": c["id"],
            "name": c["name"],
            "email": c["email"],
            "doc_content": c["doc_content"],
            "reviewed": c["reviewed"],
            "reviewed_at": c["reviewed_at"],
            "parsed_data": parsed
        })
    return results

class ReviewPayload(BaseModel):
    reviewed: bool

@app.post("/api/candidates/{candidate_id}/review")
def review_candidate(candidate_id: str, payload: ReviewPayload):
    """Saves candidate reviewed toggle directly in SQLite and syncs NetworkX."""
    try:
        db.toggle_candidate_review(candidate_id, payload.reviewed)
        sync_graph_from_db()
        return {"status": "success", "candidate_id": candidate_id, "reviewed": payload.reviewed}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database toggle failed: {e}")

@app.get("/api/models")
def get_ollama_models():
    """Queries local Ollama tags API and lists models."""
    active = extractor.get_active_model()
    try:
        response = httpx.get("http://127.0.0.1:11434/api/tags", timeout=3.0)
        if response.status_code == 200:
            models_data = response.json()
            models_list = [m["name"] for m in models_data.get("models", [])]
            return {"active": active, "models": models_list}
    except Exception:
        pass
    # Fallback to detected models if offline or failing
    return {"active": active, "models": ["gemma4:latest", "qwen2.5-coder:14b", "kimi-k2.6:cloud"]}

class ModelPayload(BaseModel):
    model: str

@app.post("/api/models/select")
def select_ollama_model(payload: ModelPayload):
    """Changes the active model for Ollama generation."""
    try:
        extractor.set_active_model(payload.model)
        return {"status": "success", "active_model": payload.model}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/gmail/sync")
def sync_gmail_inbox():
    """Polls real IMAP inbox or executes mock Sync download triggers."""
    real_success, message = run_real_gmail_sync()
    if real_success:
        return {"status": "success", "source": "real", "message": message}
        
    # Run the mock sync demo
    mock_success, mock_msg = run_mock_gmail_sync()
    return {"status": "success", "source": "mock", "message": f"Real connection skipped: {message}. {mock_msg}"}

@app.post("/api/reset")
def reset_system():
    db.reset_database()
    global_graph.clear()
    ingestor.graph = global_graph
    
    # Empty files in upload and watch folders
    for folder in [UPLOAD_DIR, WATCH_DIR]:
        for filename in os.listdir(folder):
            file_path = os.path.join(folder, filename)
            try:
                if os.path.isfile(file_path) or os.path.islink(file_path):
                    os.unlink(file_path)
            except Exception as e:
                print(f"Failed to delete {file_path}. Reason: {e}")
                
    # Also clean challenge logs and outputs
    for path in [CHALLENGE_LOG_PATH, CHALLENGE_OUT_PATH]:
        if os.path.exists(path):
            try:
                os.remove(path)
            except Exception:
                pass
                
    # Reset status
    global challenge_state
    challenge_state = {
        "status": "idle",
        "elapsed_seconds": 0.0,
        "error": None
    }
                
    return {"status": "success", "message": "System reset completed (including challenge assets)."}

# ----------------------------------------------------
# REDROB HACKATHON CHALLENGE ENDPOINTS
# ----------------------------------------------------
challenge_state = {
    "status": "idle",
    "elapsed_seconds": 0.0,
    "error": None
}

CHALLENGE_LOG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "challenge_run.log")
CHALLENGE_OUT_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "challenge_submission.csv")

def find_candidates_file():
    # 1. Check local data/ folder inside workspace (prioritize user copied location)
    local_data = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
    if os.path.exists(local_data):
        for fname in ["candidates.jsonl", "candidates.jsonl.gz"]:
            path = os.path.join(local_data, fname)
            if os.path.exists(path):
                return path

    # 2. Check env CHALLENGE_DIR
    challenge_dir = os.getenv("CHALLENGE_DIR", "")
    if challenge_dir:
        for fname in ["candidates.jsonl", "candidates.jsonl.gz"]:
            path = os.path.join(challenge_dir, fname)
            if os.path.exists(path):
                return path
                
    # 3. Check local challenge_assets/ symlink
    local_assets = os.path.join(os.path.dirname(os.path.dirname(__file__)), "challenge_assets")
    if os.path.exists(local_assets):
        for fname in ["candidates.jsonl", "candidates.jsonl.gz"]:
            path = os.path.join(local_assets, fname)
            if os.path.exists(path):
                return path
                
    # 4. Check directly in Downloads or default folder
    downloads_default = r"C:\Users\rentk\Downloads\[PUB] India_runs_data_and_ai_challenge\[PUB] India_runs_data_and_ai_challenge\India_runs_data_and_ai_challenge"
    if os.path.exists(downloads_default):
        for fname in ["candidates.jsonl", "candidates.jsonl.gz"]:
            path = os.path.join(downloads_default, fname)
            if os.path.exists(path):
                return path
                
    return None

def run_challenge_worker(candidates_path):
    global challenge_state
    challenge_state["status"] = "running"
    challenge_state["error"] = None
    start_time = time.time()
    
    os.makedirs(os.path.dirname(CHALLENGE_LOG_PATH), exist_ok=True)
    try:
        with open(CHALLENGE_LOG_PATH, "w", encoding="utf-8") as f:
            f.write("[SYSTEM] Challenge ranking pipeline started.\n")
    except Exception:
        pass
        
    try:
        cmd = [
            sys.executable,
            "run_challenge.py",
            "--candidates", candidates_path,
            "--out", CHALLENGE_OUT_PATH
        ]
        
        with open(CHALLENGE_LOG_PATH, "a", encoding="utf-8") as log_file:
            process = subprocess.Popen(
                cmd,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1
            )
            
            process.wait()
            
            if process.returncode == 0:
                challenge_state["status"] = "completed"
            else:
                challenge_state["status"] = "failed"
                challenge_state["error"] = f"Exit code {process.returncode}"
    except Exception as e:
        challenge_state["status"] = "failed"
        challenge_state["error"] = str(e)
        try:
            with open(CHALLENGE_LOG_PATH, "a", encoding="utf-8") as log_file:
                log_file.write(f"\n[SYSTEM ERROR] Pipeline failed: {e}\n")
        except Exception:
            pass
    finally:
        challenge_state["elapsed_seconds"] = time.time() - start_time

@app.post("/api/challenge/run")
def start_challenge_run():
    global challenge_state
    if challenge_state["status"] == "running":
        return {"status": "already_running", "message": "Pipeline is already running."}
        
    candidates_path = find_candidates_file()
    if not candidates_path:
        raise HTTPException(status_code=404, detail="Candidates data file (candidates.jsonl or candidates.jsonl.gz) not found in challenge path.")
        
    thread = Thread(target=run_challenge_worker, args=(candidates_path,))
    thread.daemon = True
    thread.start()
    
    return {"status": "started", "message": "Challenge ranking pipeline successfully started in background."}

@app.get("/api/challenge/status")
def get_challenge_status():
    global challenge_state
    
    logs = ""
    if os.path.exists(CHALLENGE_LOG_PATH):
        try:
            with open(CHALLENGE_LOG_PATH, "r", encoding="utf-8") as f:
                logs = f.read()
        except Exception as e:
            logs = f"Failed to read logs: {e}"
            
    return {
        "status": challenge_state["status"],
        "elapsed": round(challenge_state["elapsed_seconds"], 2),
        "error": challenge_state["error"],
        "logs": logs
    }

@app.get("/api/challenge/results")
def get_challenge_results():
    import csv
    import gzip
    if not os.path.exists(CHALLENGE_OUT_PATH):
        return {"status": "not_found", "message": "Submission CSV file does not exist yet. Please run the ranker."}
        
    # Parse CSV file
    rows = []
    try:
        with open(CHALLENGE_OUT_PATH, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                rows.append({
                    "candidate_id": row.get("candidate_id", ""),
                    "rank": int(row.get("rank", 0)),
                    "score": float(row.get("score", 0.0)),
                    "reasoning": row.get("reasoning", "")
                })
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read submission CSV: {e}")
        
    # Run the validation check via validator script
    validator_errors = []
    validator_script = os.path.join(os.path.dirname(os.path.dirname(__file__)), "challenge_assets", "validate_submission.py")
    if not os.path.exists(validator_script):
        challenge_dir = os.getenv("CHALLENGE_DIR", "")
        if challenge_dir:
            validator_script = os.path.join(challenge_dir, "validate_submission.py")
            
    if os.path.exists(validator_script):
        try:
            res = subprocess.run(
                [sys.executable, validator_script, CHALLENGE_OUT_PATH],
                capture_output=True,
                text=True
            )
            if res.returncode != 0:
                for line in res.stdout.split('\n'):
                    if line.strip().startswith('- '):
                        validator_errors.append(line.strip()[2:])
                if not validator_errors:
                    validator_errors.append(res.stdout or res.stderr or "Validator exited with non-zero status code.")
        except Exception as e:
            validator_errors.append(f"Failed to run validator script: {e}")
    else:
        validator_errors.append("Validator script (validate_submission.py) not found in challenge folder.")
        
    # Audit for honeypots and IT services (Read cached stats from challenge_stats.json)
    stats_path = os.path.join(os.path.dirname(CHALLENGE_OUT_PATH), "challenge_stats.json")
    honeypots_count = 0
    consulting_count = 0
    scanned_count = 0
    elapsed_seconds = None
    if os.path.exists(stats_path):
        try:
            with open(stats_path, "r", encoding="utf-8") as sf:
                stats_data = json.load(sf)
                honeypots_count = stats_data.get("honeypot_count", 0)
                consulting_count = stats_data.get("consulting_count", 0)
                scanned_count = stats_data.get("scanned_count", 0)
                elapsed_seconds = stats_data.get("elapsed_seconds")
        except Exception:
            pass

    honeypots_in_top100 = []
    consulting_in_top100 = []
    candidates_path = find_candidates_file()
    if candidates_path and os.path.exists(CHALLENGE_OUT_PATH):
        try:
            from src.submission_audit import audit_top100
            top_audit = audit_top100(CHALLENGE_OUT_PATH, candidates_path)
            honeypots_in_top100 = top_audit.get("honeypots_in_top100", [])
            consulting_in_top100 = top_audit.get("consulting_in_top100", [])
        except Exception:
            pass
            
    return {
        "status": "success",
        "rows": rows,
        "validation_errors": validator_errors,
        "audit": {
            "honeypots_count": honeypots_count,
            "consulting_count": consulting_count,
            "scanned_count": scanned_count,
            "elapsed_seconds": elapsed_seconds,
            "honeypots_in_top100": honeypots_in_top100,
            "honeypots_in_top100_count": len(honeypots_in_top100),
            "consulting_in_top100": consulting_in_top100,
            "consulting_in_top100_count": len(consulting_in_top100),
        }
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("src.main:app", host="127.0.0.1", port=8000, reload=True)


import json
import networkx as nx

import src.db as db
import src.extractor as extractor
import src.graph_engine as ge
import src.orchestrator as orchestrator

def test_pipeline():
    print("--- 1. Initializing Database Schema ---")
    db.init_db()
    db.reset_database()
    print("Database schema initialized and database wiped.")
    
    print("\n--- 2. Pre-seeding Graph SQL Database ---")
    # Ingest Candidate 1: Alex
    db.save_candidate_graph(
        candidate_id="cand_alex",
        name="Alex Rivera",
        email="alex.rivera@backendwizard.io",
        doc_content="Resume content of Alex Rivera, Senior Backend Engineer...",
        parsed_json_str=json.dumps({"roles": [{"title": "Senior Backend Engineer", "years": 5}], "skills": ["Python", "FastAPI", "SQL", "PostgreSQL", "Docker", "Redis", "Kubernetes"]}),
        roles=[{"title": "Senior Backend Engineer", "years": 5}],
        skills=["Python", "FastAPI", "SQL", "PostgreSQL", "Docker", "Redis", "Kubernetes"]
    )
    
    # Ingest Candidate 2: Chloe
    db.save_candidate_graph(
        candidate_id="cand_chloe",
        name="Chloe Chen",
        email="chloe.chen@mobilepagemaster.com",
        doc_content="Resume content of Chloe Chen, Frontend Developer and mobile app developer...",
        parsed_json_str=json.dumps({"roles": [{"title": "Frontend Developer", "years": 3}], "skills": ["UI/UX", "Figma", "Flutter", "React Native", "Javascript", "CSS"]}),
        roles=[{"title": "Frontend Developer", "years": 3}],
        skills=["UI/UX", "Figma", "Flutter", "React Native", "Javascript", "CSS"]
    )
    print("Pre-seeded 2 mock candidates in SQLite.")
    
    print("\n--- 3. Rebuilding NetworkX Graph ---")
    nodes, edges = db.load_graph_data()
    print(f"Loaded nodes from DB: {len(nodes)}")
    print(f"Loaded edges from DB: {len(edges)}")
    
    graph = nx.DiGraph()
    for node in nodes:
        graph.add_node(node["id"], type=node["type"])
    for edge in edges:
        graph.add_edge(edge["source"], edge["target"], relation=edge["relation"], tenure=edge["tenure"])
        
    print(f"NetworkX graph built: {len(graph.nodes)} nodes, {len(graph.edges)} edges.")
    
    print("\n--- 4. Testing Recruiter Query Translation ---")
    queries = [
        "Need a backend wizard with experience in FastAPI and Docker",
        "Looking for a mobile developer who can build pretty apps using Flutter and Figma"
    ]
    
    for q in queries:
        print(f"\nRecruiter Query: '{q}'")
        # Call query translation
        translation = extractor.translate_query(q)
        print(f"Ollama/Fallback Translation: {translation}")
        
        # Call detailed ranking engine
        matches = ge.rank_candidates_detailed(graph, translation["roles"], translation["skills"])
        print("Candidate shortlists matches:")
        for idx, item in enumerate(matches):
            print(f"  {idx+1}. Candidate: {item['candidate_id']} | Score: {item['score']} | Matched Roles: {item['matched_roles']} | Matched Skills: {item['matched_skills']}")

if __name__ == "__main__":
    test_pipeline()

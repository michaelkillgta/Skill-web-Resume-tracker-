import json
from pydantic import BaseModel, Field
import src.extractor as extractor
import src.graph_engine as ge
import src.db as db

class SearchBlueprint(BaseModel):
    roles: list[str] = Field(default=[], description="List of standard job titles extracted from the query")
    skills: list[str] = Field(default=[], description="List of core technical skills extracted from the query")

def execute_agentic_search_pipeline(user_query: str, active_graph, graph_limit: int = 100) -> str:
    """
    Orchestrates:
    1. Query Translation (using local Ollama gemma4:latest or fallback client)
    2. Graph Match Traversal (intersecting nodes instantly)
    3. Final Result Output (detailed JSON)
    """
    trace_steps = []
    
    trace_steps.append("Step 1: Intercepted natural query: '" + user_query + "'")
    
    # 1. Translate messy query to standard roles/skills
    trace_steps.append("Step 2: Executing Query Translation agent (local Ollama gemma4:latest)...")
    try:
        blueprint_data = extractor.translate_query(user_query)
        roles = blueprint_data.get("roles", [])
        skills = blueprint_data.get("skills", [])
        trace_steps.append(f"Step 3: Translation complete. Roles: {roles}, Skills: {skills}")
    except Exception as e:
        trace_steps.append(f"Step 3 [Warning]: Translation error ({e}). Using empty search blueprint.")
        roles, skills = [], []
        
    # 2. Hand off translated targets to the fast graph execution engine
    pool_size = db.get_candidate_count()
    trace_steps.append(f"Step 4: Scanning candidate pool ({pool_size:,} verified profiles, fake resumes pre-filtered)...")

    if pool_size > 500:
        detailed_shortlist = db.search_candidates_ranked(roles, skills, limit=graph_limit)
        ranked_shortlist = [(c["candidate_id"], c["score"]) for c in detailed_shortlist]
        trace_steps.append("Step 4b: Using high-speed SQL graph traversal for large pool.")
    else:
        trace_steps.append("Step 4b: Using in-memory NetworkX graph traversal.")
        ranked_shortlist = ge.rank_candidates_by_graph_intersection(
            graph=active_graph,
            target_roles=roles,
            target_skills=skills
        )[:graph_limit]
        detailed_shortlist = ge.rank_candidates_detailed(
            graph=active_graph,
            target_roles=roles,
            target_skills=skills
        )[:graph_limit]
    
    trace_steps.append(f"Step 5: Ranking complete. Found {len(detailed_shortlist)} matching candidates after filtering.")
    
    # Build subgraph for top matches (for spiderweb visualization)
    top_ids = [c["candidate_id"] for c in detailed_shortlist[:min(50, len(detailed_shortlist))]]
    graph_subgraph = db.build_subgraph_for_candidates(top_ids)
    
    return json.dumps({
        "status": "success",
        "blueprint": {
            "roles": roles,
            "skills": skills
        },
        "shortlist": ranked_shortlist,
        "detailed_shortlist": detailed_shortlist,
        "graph": graph_subgraph,
        "pool_size": pool_size,
        "trace": trace_steps
    })

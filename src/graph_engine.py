import networkx as nx

def rank_candidates_by_graph_intersection(graph: nx.DiGraph, target_roles: list, target_skills: list) -> list:
    """
    Evaluates graph path overlaps to score candidates instantly without real-time LLM overhead.
    Returns a sorted list of (candidate_id, score) tuples.
    """
    scores = {}
    
    # Normalize inputs to lowercase for exact match matching
    roles_set = set([r.lower() for r in target_roles])
    skills_set = set([s.lower() for s in target_skills])
    
    for node, attributes in graph.nodes(data=True):
        if attributes.get("type") == "candidate":
            match_score = 0
            # Inspect all paths directly connected to this candidate node
            for neighbor in graph.neighbors(node):
                edge_data = graph.get_edge_data(node, neighbor)
                
                # Check match against target professional roles
                if edge_data.get("relation") == "worked_as":
                    # Check exact match or substring overlap
                    role_matched = False
                    if neighbor in roles_set:
                        role_matched = True
                    else:
                        for r in target_roles:
                            r_low = r.lower().strip()
                            if r_low in neighbor or neighbor in r_low:
                                role_matched = True
                                break
                    if role_matched:
                        match_score += 10 + edge_data.get("tenure", 0) # Base weight + experience tenure
                    
                # Check match against target technical skills
                if neighbor in skills_set and edge_data.get("relation") == "possesses":
                    match_score += 5
                    
            if match_score > 0:
                scores[node] = match_score
                
    # Sort candidates by descending relationship score
    return sorted(scores.items(), key=lambda x: x[1], reverse=True)

def rank_candidates_detailed(graph: nx.DiGraph, target_roles: list, target_skills: list) -> list:
    """
    Detailed scoring that returns structures with explanations for UI rendering.
    """
    results = []
    
    roles_set = set([r.lower().strip() for r in target_roles])
    skills_set = set([s.lower().strip() for s in target_skills])
    
    for node, attributes in graph.nodes(data=True):
        if attributes.get("type") == "candidate":
            score = 0
            matched_roles = []
            matched_skills = []
            
            # Inspect neighbors
            for neighbor in graph.neighbors(node):
                edge_data = graph.get_edge_data(node, neighbor)
                
                # Check match against target professional roles
                if edge_data.get("relation") == "worked_as":
                    # Check exact match or substring overlap
                    role_matched = False
                    if neighbor in roles_set:
                        role_matched = True
                    else:
                        for r in target_roles:
                            r_low = r.lower().strip()
                            if r_low in neighbor or neighbor in r_low:
                                role_matched = True
                                break
                    if role_matched:
                        tenure = edge_data.get("tenure", 0.0)
                        score += 10 + tenure
                        matched_roles.append({"title": neighbor.title(), "years": round(float(tenure), 1)})
                    
                # Check match against target technical skills
                if neighbor in skills_set and edge_data.get("relation") == "possesses":
                    score += 5
                    matched_skills.append(neighbor.title() if len(neighbor) > 3 else neighbor.upper())
            
            if score > 0:
                results.append({
                    "candidate_id": node,
                    "score": round(score, 1),
                    "matched_roles": matched_roles,
                    "matched_skills": matched_skills,
                    "name": attributes.get("name", node),
                    "email": attributes.get("email", "unknown@domain.com"),
                    "reviewed": attributes.get("reviewed", 0)
                })
                
    # Sort by score descending
    results.sort(key=lambda x: x["score"], reverse=True)
    return results

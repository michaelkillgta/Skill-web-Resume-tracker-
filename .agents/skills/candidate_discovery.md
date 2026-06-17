# Skill: Intelligent Recruiter Query Translation

## Intent
Translate ambiguous, natural language recruiter requests into explicit structural nodes (Roles & Skills).

## Processing Rules
- If the query mentions slang (e.g., "wizard", "guru", "ninja"), translate it to industry-standard tech roles.
- Map loose qualitative requests (e.g., "pretty apps", "heavy load") to concrete skills (e.g., UI/UX, Figma, Scalability, Kubernetes).
- Always output clean JSON matching the target retrieval structure.

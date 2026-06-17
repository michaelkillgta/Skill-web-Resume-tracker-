import json
import re
import httpx

OLLAMA_URL = "http://127.0.0.1:11434"
MODEL_NAME = "gemma4:latest"

def set_active_model(model_name: str):
    global MODEL_NAME
    MODEL_NAME = model_name
    print(f"[Ollama Extractor] Active model set to: {MODEL_NAME}")

def get_active_model() -> str:
    return MODEL_NAME

# Master list of common skills and roles for heuristic fallback
FALLBACK_SKILLS = [
    "python", "javascript", "typescript", "react", "next.js", "vue", "angular", "node.js", 
    "express", "fastapi", "django", "flask", "docker", "kubernetes", "aws", "gcp", "azure", 
    "sql", "postgresql", "mysql", "sqlite", "mongodb", "redis", "graphql", "git", "ci/cd", 
    "figma", "ui/ux", "flutter", "react native", "swift", "kotlin", "java", "c++", "rust", "go",
    "html", "css", "tailwind", "pytorch", "tensorflow", "scikit-learn", "pandas", "numpy",
    "faiss", "pinecone", "milvus", "qdrant", "weaviate", "embeddings", "vector", "retrieval",
    "llm", "nlp", "transformers", "langchain", "rag"
]

FALLBACK_ROLES = {
    "backend": "Backend Engineer",
    "frontend": "Frontend Engineer",
    "fullstack": "Fullstack Engineer",
    "full stack": "Fullstack Engineer",
    "mobile": "Mobile Developer",
    "android": "Mobile Developer",
    "ios": "Mobile Developer",
    "devops": "DevOps Engineer",
    "site reliability": "Site Reliability Engineer",
    "data scientist": "Data Scientist",
    "data science": "Data Scientist",
    "machine learning": "Machine Learning Engineer",
    "ai engineer": "AI Engineer",
    "product manager": "Product Manager",
    "ui/ux designer": "UI/UX Designer",
    "designer": "UI/UX Designer",
    "wizard": "Software Engineer",
    "guru": "Software Engineer",
    "ninja": "Software Engineer",
    "master": "Software Engineer",
    "search": "Search Engineer",
    "vector": "Search Engineer",
    "backend engineer": "Backend Engineer",
    "frontend engineer": "Frontend Engineer",
    "software engineer": "Software Engineer",
}

def call_ollama(prompt: str, system_prompt: str = "") -> str:
    """Helper to send a synchronous request to the local Ollama instance."""
    try:
        payload = {
            "model": MODEL_NAME,
            "prompt": f"{system_prompt}\n\nUser Content:\n{prompt}" if system_prompt else prompt,
            "stream": False,
            "options": {
                "temperature": 0.1
            }
        }
        # Run request with short timeout (15s) so the app doesn't hang indefinitely if Ollama is slow
        with httpx.Client(timeout=15.0) as client:
            response = client.post(f"{OLLAMA_URL}/api/generate", json=payload)
            if response.status_code == 200:
                data = response.json()
                return data.get("response", "").strip()
    except Exception as e:
        print(f"[Ollama Warning] Request failed or timed out: {e}. Running fallback extractor.")
    return ""

def clean_json_response(raw_text: str) -> str:
    """Extracts raw JSON structure from LLM response markers."""
    # Find JSON blocks if LLM wrapped it in ```json ... ```
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    
    # Otherwise find first { and last }
    start = raw_text.find("{")
    end = raw_text.rfind("}")
    if start != -1 and end != -1:
        return raw_text[start:end+1].strip()
    
    return raw_text.strip()

def extract_candidate_data_heuristic(doc_text: str) -> dict:
    """Regex-based fallback extraction if Ollama is not available."""
    # Try to find email
    email_match = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", doc_text)
    email = email_match.group(0) if email_match else "unknown@domain.com"
    
    # Try to find name (usually near the top or first non-empty lines)
    name = "Unknown Candidate"
    lines = [line.strip() for line in doc_text.split("\n") if line.strip()]
    if lines:
        # Avoid lines starting with email or phone or links
        for line in lines[:5]:
            if "@" not in line and "phone" not in line.lower() and "http" not in line.lower() and len(line) < 40:
                name = line.replace("#", "").strip()
                break
                
    # Extracted skills
    skills = []
    text_lower = doc_text.lower()
    for skill in FALLBACK_SKILLS:
        # Match skill with word boundaries
        pattern = r"\b" + re.escape(skill) + r"\b"
        if re.search(pattern, text_lower):
            skills.append(skill.title() if len(skill) > 3 else skill.upper())
            
    # Extracted roles
    roles = []
    for key, role_title in FALLBACK_ROLES.items():
        if key in text_lower:
            # Estimate years of experience (look for text like '3 years', '3+ yrs' near the role name)
            # Default to 2 years
            years = 2.0
            pattern = re.escape(key) + r".{0,100}?(?P<years>\d+(?:\.\d+)?)\s*(?:year|yr|lpa)"
            role_match = re.search(pattern, text_lower, re.DOTALL)
            if role_match:
                try:
                    years = float(role_match.group("years"))
                except ValueError:
                    pass
            
            # Avoid duplicate roles in the list
            if not any(r["title"] == role_title for r in roles):
                roles.append({"title": role_title, "years": years})
                
    # If no roles found, seed a generic developer role
    if not roles:
        roles.append({"title": "Software Engineer", "years": 1.0})
        
    return {
        "name": name,
        "email": email,
        "roles": roles,
        "skills": list(set(skills))
    }

def extract_candidate_data(doc_markdown: str) -> dict:
    """Extracts structural JSON from resume text using Ollama (with heuristic fallback)."""
    system_prompt = (
        "You are an expert recruitment parser. Extract candidate details from the resume markdown. "
        "Return ONLY a clean, valid JSON object following this exact schema. Do not output any notes, "
        "markdown codeblock tags (like ```json), or conversational text.\n"
        "Schema:\n"
        "{\n"
        "  \"name\": \"Full Name (string)\",\n"
        "  \"email\": \"Email Address (string)\",\n"
        "  \"roles\": [\n"
        "    { \"title\": \"Standardized Job Title (string)\", \"years\": \"Years of Experience in this role (float)\" }\n"
        "  ],\n"
        "  \"skills\": [ \"List of Technical Skills (array of strings)\" ]\n"
        "}"
    )
    
    response_text = call_ollama(doc_markdown, system_prompt)
    if response_text:
        try:
            cleaned_json = clean_json_response(response_text)
            data = json.loads(cleaned_json)
            # Validate structure
            if "name" in data and "roles" in data and "skills" in data:
                # Ensure correct types
                if not isinstance(data.get("roles"), list):
                    data["roles"] = []
                if not isinstance(data.get("skills"), list):
                    data["skills"] = []
                return data
        except Exception as e:
            print(f"[Ollama Warning] JSON parsing error from model output: {e}. Raw response: {response_text[:300]}")
            
    # Fallback
    return extract_candidate_data_heuristic(doc_markdown)

def translate_query_heuristic(user_query: str) -> dict:
    """Translates recruiter queries to standardized structures using keywords."""
    query_lower = user_query.lower()
    
    roles = []
    # Translate slang terms
    for key, role_title in FALLBACK_ROLES.items():
        if key in query_lower:
            if role_title not in roles:
                roles.append(role_title)
                
    # Also look for any words ending in 'developer' or 'engineer' or 'designer'
    dev_matches = re.findall(r"\b\w+\s+(?:developer|engineer|designer|architect|programmer)\b", query_lower)
    for match in dev_matches:
        match_title = match.title()
        if match_title not in roles:
            roles.append(match_title)
            
    # Extract skills
    skills = []
    for skill in FALLBACK_SKILLS:
        pattern = r"\b" + re.escape(skill) + r"\b"
        if re.search(pattern, query_lower):
            skills.append(skill.title() if len(skill) > 3 else skill.upper())
            
    # Add defaults if nothing matches
    if not roles and not skills:
        roles.append("Software Engineer")
        
    return {
        "roles": roles,
        "skills": list(set(skills))
    }

def translate_query(user_query: str) -> dict:
    """Translates messy query to standard roles/skills with Ollama (with heuristic fallback)."""
    system_prompt = (
        "You are a recruitment agent. Translate ambiguous natural language query into standardized search targets. "
        "Map slang to industry titles (e.g. 'ninja' -> 'Engineer') and qualitative text to skills (e.g. 'heavy traffic' -> 'Scalability'). "
        "Return ONLY a clean, valid JSON object. Do not include markdown codeblocks (like ```json) or explanations.\n"
        "Schema:\n"
        "{\n"
        "  \"roles\": [ \"Standardized Job Titles (array of strings)\" ],\n"
        "  \"skills\": [ \"Core Technical Skills (array of strings)\" ]\n"
        "}"
    )
    
    response_text = call_ollama(user_query, system_prompt)
    if response_text:
        try:
            cleaned_json = clean_json_response(response_text)
            data = json.loads(cleaned_json)
            if "roles" in data and "skills" in data:
                return data
        except Exception as e:
            print(f"[Ollama Warning] Query parsing error: {e}. Running fallback translator.")
            
    return translate_query_heuristic(user_query)

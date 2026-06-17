import json
from docling.document_converter import DocumentConverter
import networkx as nx
import src.db as db

class CandidateIngestor:
    def __init__(self):
        # Initialize Docling converter
        self.converter = DocumentConverter()
        self.graph = nx.DiGraph()

    def parse_resume(self, pdf_path: str) -> str:
        """Converts PDF to structured markdown using lightweight offline pypdf parser."""
        try:
            import pypdf
            reader = pypdf.PdfReader(pdf_path)
            text = ""
            for page in reader.pages:
                t = page.extract_text()
                if t:
                    text += t + "\n"
            if text.strip():
                return text
        except Exception as e:
            print(f"[Ingestion Warning] pypdf failed: {e}")
            
        # Fallback to last-resort text decoder
        try:
            with open(pdf_path, 'rb') as f:
                content = f.read()
            ascii_text = "".join(chr(c) if 32 <= c <= 126 or c in [10, 13] else " " for c in content)
            clean_text = " ".join(ascii_text.split())
            if clean_text:
                return f"Raw decoded text fallback:\n{clean_text[:5000]}"
        except Exception as e2:
            pass
            
        raise Exception("All PDF parsing strategies failed.")

    def build_candidate_nodes(self, candidate_id: str, extracted_json: str, name: str = "", email: str = "", raw_markdown: str = ""):
        """
        Parses candidate roles and skills, saves them to SQLite Graph SQL, and updates NetworkX.
        Expects extracted_json containing:
        { "roles": [{"title": "Backend Eng", "years": 3}], "skills": ["Python", "Docker"] }
        """
        data = json.loads(extracted_json) if isinstance(extracted_json, str) else extracted_json
        
        # Load elements
        candidate_name = name or data.get("name", candidate_id)
        candidate_email = email or data.get("email", "unknown@domain.com")
        roles = data.get("roles", [])
        skills = data.get("skills", [])
        
        # 1. Save directly to Graph SQL SQLite Database
        db.save_candidate_graph(
            candidate_id=candidate_id,
            name=candidate_name,
            email=candidate_email,
            doc_content=raw_markdown,
            parsed_json_str=json.dumps(data),
            roles=roles,
            skills=skills
        )
        
        # 2. Build in-memory NetworkX DiGraph node connections
        self.graph.add_node(candidate_id, type="candidate", name=candidate_name, email=candidate_email)
        
        for role in roles:
            role_title = role.get("title", "").strip().lower()
            if not role_title:
                continue
            tenure = role.get("years", 0)
            self.graph.add_node(role_title, type="role")
            self.graph.add_edge(candidate_id, role_title, relation="worked_as", tenure=tenure)
            
        for skill in skills:
            skill_name = skill.strip().lower()
            if not skill_name:
                continue
            self.graph.add_node(skill_name, type="skill")
            self.graph.add_edge(candidate_id, skill_name, relation="possesses")
            
        return self.graph

import requests
import json

def test_queries():
    backend_url = "http://127.0.0.1:8000/api/search"
    
    queries = [
        "Need a backend wizard with experience in FastAPI and Docker",
        "Looking for a mobile developer who can build pretty pages using Flutter and Figma",
        "We want a data science guru who knows PyTorch and Python"
    ]
    
    for q in queries:
        print(f"\nRecruiter Query: '{q}'")
        try:
            response = requests.post(backend_url, json={"query": q}, timeout=15.0)
            if response.status_code == 200:
                result = response.json()
                print("--- Search Result Details ---")
                print(f"Roles Extracted: {result['blueprint']['roles']}")
                print(f"Skills Extracted: {result['blueprint']['skills']}")
                print("Trace Steps:")
                for step in result['trace']:
                    print(f"  {step}")
                print("Matches Shortlist:")
                for cand in result['detailed_shortlist']:
                    print(f"  - Candidate: {cand['candidate_id']} | Score: {cand['score']} pts")
                    print(f"    Matched Roles: {cand['matched_roles']}")
                    print(f"    Matched Tech Skills: {cand['matched_skills']}")
            else:
                print(f"Failed. Status code: {response.status_code}. Response: {response.text}")
        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    test_queries()

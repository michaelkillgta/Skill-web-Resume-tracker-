import os
import requests
import json

def ingest_resumes():
    backend_url = "http://127.0.0.1:8000/api/upload"
    test_dir = "test_resumes"
    
    if not os.path.exists(test_dir):
        print(f"Directory '{test_dir}' not found. Please run create_mock_resumes.py first.")
        return
        
    resumes = [f for f in os.listdir(test_dir) if f.endswith(".pdf")]
    
    if not resumes:
        print("No PDF resumes found in test_resumes folder.")
        return
        
    print(f"Found {len(resumes)} resumes to ingest.")
    
    for filename in resumes:
        file_path = os.path.join(test_dir, filename)
        print(f"\nIngesting {filename}...")
        
        try:
            with open(file_path, "rb") as f:
                files = {"file": (filename, f, "application/pdf")}
                response = requests.post(backend_url, files=files, timeout=60.0)
                
            if response.status_code == 200:
                result = response.json()
                print(f"Successfully ingested {filename}!")
                print(f"Extracted Name: {result['extracted_data']['name']}")
                print(f"Extracted Email: {result['extracted_data']['email']}")
                print(f"Extracted Roles: {result['extracted_data']['roles']}")
                print(f"Extracted Skills: {result['extracted_data']['skills']}")
            else:
                print(f"Failed to ingest {filename}. Status: {response.status_code}. Response: {response.text}")
        except Exception as e:
            print(f"Error during ingestion of {filename}: {e}")

if __name__ == "__main__":
    ingest_resumes()

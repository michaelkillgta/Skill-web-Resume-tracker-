import requests
import time
import os

BASE_URL = "http://127.0.0.1:8000/api"

def test_enhancements():
    print("--- 1. Querying Ollama Models ---")
    try:
        res = requests.get(f"{BASE_URL}/models")
        if res.status_code == 200:
            data = res.json()
            print(f"Active Model: {data['active']}")
            print(f"Available Models: {data['models']}")
        else:
            print(f"Failed to fetch models: {res.status_code} - {res.text}")
    except Exception as e:
        print(f"Error checking models: {e}")
        
    print("\n--- 2. Selecting a Model ---")
    try:
        payload = {"model": "qwen2.5-coder:14b"}
        res = requests.post(f"{BASE_URL}/models/select", json=payload)
        if res.status_code == 200:
            print(f"Model select response: {res.json()}")
        else:
            print(f"Failed to select model: {res.status_code} - {res.text}")
            
        # Swap back to gemma4
        requests.post(f"{BASE_URL}/models/select", json={"model": "gemma4:latest"})
    except Exception as e:
        print(f"Error selecting model: {e}")

    print("\n--- 3. Testing Gmail Inbox Sync (Mock Mode) ---")
    try:
        res = requests.post(f"{BASE_URL}/gmail/sync")
        if res.status_code == 200:
            print(f"Gmail Sync Output: {res.json()['message']}")
        else:
            print(f"Failed to sync Gmail: {res.status_code} - {res.text}")
    except Exception as e:
        print(f"Error syncing Gmail: {e}")

    # Sleep briefly to allow watchdog thread to detect the files written by mock Gmail sync
    print("\nSleeping for 3 seconds to let Watchdog process Gmail attachments...")
    time.sleep(3.0)

    print("\n--- 4. Checking Ingested Candidates list ---")
    candidates = []
    try:
        res = requests.get(f"{BASE_URL}/candidates")
        if res.status_code == 200:
            candidates = res.json()
            print(f"Total candidates in database: {len(candidates)}")
            for c in candidates:
                print(f"  ID: {c['id']} | Name: {c['name']} | Reviewed: {c['reviewed']} (at {c['reviewed_at']})")
        else:
            print(f"Failed to fetch candidates: {res.status_code}")
    except Exception as e:
        print(f"Error listing candidates: {e}")

    if candidates:
        target_candidate = candidates[0]["id"]
        print(f"\n--- 5. Toggling Candidate Review Status for {target_candidate} ---")
        try:
            # Set to True
            res = requests.post(f"{BASE_URL}/candidates/{target_candidate}/review", json={"reviewed": True})
            if res.status_code == 200:
                print(f"Review Toggle (True) Output: {res.json()}")
            else:
                print(f"Failed to toggle: {res.status_code}")
                
            # Verify database state
            res_c = requests.get(f"{BASE_URL}/candidates")
            c_list = res_c.json()
            matched = next(c for c in c_list if c["id"] == target_candidate)
            print(f"Updated candidate state: Reviewed = {matched['reviewed']} at {matched['reviewed_at']}")
            
        except Exception as e:
            print(f"Error toggling candidate review: {e}")

if __name__ == "__main__":
    test_enhancements()

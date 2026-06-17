#!/usr/bin/env python3
import os
import sys
import argparse
import gzip
import json
import csv
import time
import heapq
from src.ranker import (
    KEYWORD_WEIGHTS,
    is_honeypot,
    is_consulting_only,
    score_candidate,
    generate_reasoning
)

def compute_stage1_keyword_score(candidate_json):
    """
    Fast keyword-based scoring for Stage 1.
    Reads fields and returns an integer score.
    """
    profile = candidate_json.get('profile', {})
    headline = profile.get('headline', '')
    summary = profile.get('summary', '')
    skills = [s.get('name', '') for s in candidate_json.get('skills', [])]
    
    # Concatenate target search text
    full_text = f"{headline} {summary} {' '.join(skills)}".lower()
    
    score = 0
    for kw, weight in KEYWORD_WEIGHTS.items():
        if kw in full_text:
            score += weight
            
    return score

def main():
    parser = argparse.ArgumentParser(description="Redrob Hackathon Candidate Discovery Ranker CLI")
    parser.add_argument("--candidates", required=True, help="Path to candidates.jsonl or candidates.jsonl.gz")
    parser.add_argument("--out", required=True, help="Path to output CSV file")
    args = parser.parse_args()
    
    start_time = time.time()
    print("[INFO] Starting Redrob Candidate Ranker...", flush=True)
    print(f"[INFO] Candidates Pool: {args.candidates}", flush=True)
    print(f"[INFO] Output Destination: {args.out}", flush=True)
    print("[INFO] Target JD: Senior AI Engineer (Founding Team - Pune/Noida)", flush=True)
    
    if not os.path.exists(args.candidates):
        print(f"[ERROR] Candidates file not found at: {args.candidates}", file=sys.stderr, flush=True)
        sys.exit(1)
        
    # Open dataset (supports gzip directly)
    if args.candidates.endswith('.gz'):
        file_handle = gzip.open(args.candidates, "rt", encoding="utf-8")
    else:
        file_handle = open(args.candidates, "r", encoding="utf-8", buffering=1024 * 1024)
        
    print("[INFO] Stage 1: Scanning candidate pool with fast keyword matcher...", flush=True)
    
    # Keep top 2000 candidates using a min-heap
    # Heap stores tuples: (keyword_score, line_index, candidate_json)
    # line_index is a tie-breaker for unique elements in the heap
    top_heap = []
    max_heap_size = 2000
    
    scanned_count = 0
    try:
        for line in file_handle:
            if not line.strip():
                continue
            scanned_count += 1
            
            cand_json = json.loads(line)
            kw_score = compute_stage1_keyword_score(cand_json)
            
            if len(top_heap) < max_heap_size:
                heapq.heappush(top_heap, (kw_score, scanned_count, cand_json))
            elif kw_score > top_heap[0][0]:
                heapq.heappushpop(top_heap, (kw_score, scanned_count, cand_json))
                    
            if scanned_count % 25000 == 0:
                print(f"  [Stage 1] Scanned {scanned_count} profiles...", flush=True)
                
    except Exception as e:
        print(f"[ERROR] Failed to read candidates pool: {e}", file=sys.stderr, flush=True)
        file_handle.close()
        sys.exit(1)
    finally:
        file_handle.close()
        
    print(f"[INFO] Stage 1 complete. Scanned {scanned_count} candidates.", flush=True)
    print(f"[INFO] Stage 2: Performing deep evaluations and honeypot screening on top {len(top_heap)} profiles...", flush=True)
    
    screened_candidates = []
    honeypot_count = 0
    consulting_count = 0
    
    # Extract candidates from the heap
    for _, _, cand in top_heap:
        # 1. Honeypot check
        honeypot_flag, reason = is_honeypot(cand)
        if honeypot_flag:
            honeypot_count += 1
            continue
            
        # 2. Consulting firm check
        if is_consulting_only(cand):
            consulting_count += 1
            continue
            
        # 3. Calculate score
        cand_score = score_candidate(cand)
        screened_candidates.append({
            'candidate_id': cand['candidate_id'],
            'score': cand_score,
            'json_data': cand
        })
        
    print(f"[INFO] Screening complete. Excluded {honeypot_count} honeypots and {consulting_count} IT-consulting profiles.", flush=True)
    print(f"[INFO] Stage 3: Sorting and selecting top 100 candidates with tie-breaking...", flush=True)
    
    # Sort: 1) score descending, 2) candidate_id ascending (alphabetically)
    screened_candidates.sort(key=lambda x: (-x['score'], x['candidate_id']))
    
    top_100 = screened_candidates[:100]
    
    # If we have less than 100 candidates (highly unlikely given 2000 pool), fill with empty/dummies or warn
    if len(top_100) < 100:
        print(f"[WARNING] Only found {len(top_100)} candidates matching criteria. Filling to 100.", flush=True)
        
    print("[INFO] Stage 4: Generating custom non-templated reasonings for top 100...", flush=True)
    
    # Write output to CSV
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    
    try:
        with open(args.out, "w", newline="", encoding="utf-8") as csvfile:
            writer = csv.writer(csvfile)
            # Write Header
            writer.writerow(["candidate_id", "rank", "score", "reasoning"])
            
            for rank_idx, cand_item in enumerate(top_100):
                rank = rank_idx + 1
                cand_id = cand_item['candidate_id']
                score = cand_item['score']
                reasoning = generate_reasoning(cand_item['json_data'], rank)
                writer.writerow([cand_id, rank, score, reasoning])
                
        print(f"[SUCCESS] CSV submission file written to: {args.out}", flush=True)
        
        # Write stats JSON file in the same directory
        stats_path = os.path.join(os.path.dirname(os.path.abspath(args.out)), "challenge_stats.json")
        stats_data = {
            "scanned_count": scanned_count,
            "honeypot_count": honeypot_count,
            "consulting_count": consulting_count,
            "elapsed_seconds": time.time() - start_time
        }
        with open(stats_path, "w", encoding="utf-8") as sf:
            json.dump(stats_data, sf, indent=2)
            
    except Exception as e:
        print(f"[ERROR] Failed to write CSV or stats file: {e}", file=sys.stderr, flush=True)
        sys.exit(1)
        
    elapsed = time.time() - start_time
    print(f"[SUCCESS] Pipeline completed successfully in {elapsed:.2f} seconds.", flush=True)

if __name__ == "__main__":
    main()

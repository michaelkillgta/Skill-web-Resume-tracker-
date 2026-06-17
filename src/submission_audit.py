"""Audit helpers for hackathon CSV submissions."""
import csv
import json

from src.ranker import is_honeypot, is_consulting_only


def load_candidates_by_id(candidates_path, wanted_ids):
    found = {}
    wanted = set(wanted_ids)
    with open(candidates_path, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            cand = json.loads(line)
            cid = cand.get("candidate_id")
            if cid in wanted:
                found[cid] = cand
                if len(found) == len(wanted):
                    break
    return found


def audit_top100(csv_path, candidates_path):
    top_ids = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            top_ids.append(row["candidate_id"].strip())

    profiles = load_candidates_by_id(candidates_path, top_ids)
    honeypots = []
    consulting = []
    missing = []

    for cid in top_ids:
        cand = profiles.get(cid)
        if not cand:
            missing.append(cid)
            continue
        if is_honeypot(cand)[0]:
            honeypots.append(cid)
        elif is_consulting_only(cand):
            consulting.append(cid)

    return {
        "top_count": len(top_ids),
        "honeypots_in_top100": honeypots,
        "consulting_in_top100": consulting,
        "missing_profiles": missing,
    }

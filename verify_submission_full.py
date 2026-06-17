#!/usr/bin/env python3
"""
End-to-end hackathon verification:
  1. Run ranking pipeline
  2. Validate CSV format
  3. Audit honeypots in top-100
  4. Check determinism (optional second run)
  5. Report timing from challenge_stats.json
"""
import argparse
import csv
import json
import os
import subprocess
import sys
import time

from validate_submission import validate_submission
from src.submission_audit import audit_top100


def find_candidates_file():
    for path in [
        "data/candidates.jsonl",
        "challenge_assets/candidates.jsonl",
    ]:
        if os.path.exists(path):
            return path
    return None


def run_ranker(candidates_path, out_path):
    cmd = [
        sys.executable,
        "run_challenge.py",
        "--candidates", candidates_path,
        "--out", out_path,
    ]
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True)
    elapsed = time.time() - t0
    return proc, elapsed


def read_stats(stats_path):
    if not os.path.exists(stats_path):
        return {}
    with open(stats_path, "r", encoding="utf-8") as f:
        return json.load(f)


def main():
    parser = argparse.ArgumentParser(description="Verify hackathon submission end-to-end")
    parser.add_argument("--candidates", default=None, help="Path to candidates.jsonl")
    parser.add_argument("--out", default="data/challenge_submission.csv", help="Output CSV path")
    parser.add_argument("--skip-run", action="store_true", help="Only validate existing CSV")
    parser.add_argument("--check-determinism", action="store_true", help="Run twice and diff CSVs")
    args = parser.parse_args()

    candidates_path = args.candidates or find_candidates_file()
    if not candidates_path:
        print("[FAIL] candidates.jsonl not found")
        sys.exit(1)

    out_path = args.out
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    stats_path = os.path.join(os.path.dirname(os.path.abspath(out_path)), "challenge_stats.json")

    print("=" * 60)
    print("HACKATHON SUBMISSION VERIFICATION")
    print("=" * 60)

    if not args.skip_run:
        print(f"\n[1] Running ranker: {candidates_path} -> {out_path}")
        proc, wall = run_ranker(candidates_path, out_path)
        print(proc.stdout or "")
        if proc.stderr:
            print(proc.stderr, file=sys.stderr)
        if proc.returncode != 0:
            print(f"[FAIL] run_challenge.py exited {proc.returncode}")
            sys.exit(1)
        print(f"    Wall time: {wall:.2f}s")
        stats = read_stats(stats_path)
        if stats:
            print(f"    Scanned: {stats.get('scanned_count', '?')}")
            print(f"    Honeypots excluded (stage 2): {stats.get('honeypot_count', '?')}")
            print(f"    Consulting excluded (stage 2): {stats.get('consulting_count', '?')}")
            print(f"    Pipeline elapsed: {stats.get('elapsed_seconds', '?'):.2f}s")

        if args.check_determinism:
            out2 = out_path.replace(".csv", "_run2.csv")
            print(f"\n[1b] Determinism check (second run -> {out2})")
            proc2, _ = run_ranker(candidates_path, out2)
            if proc2.returncode != 0:
                print("[FAIL] Second run failed")
                sys.exit(1)
            with open(out_path, "rb") as a, open(out2, "rb") as b:
                if a.read() != b.read():
                    print("[FAIL] CSV outputs differ between runs")
                    sys.exit(1)
            print("    PASS: identical output on two runs")
            os.remove(out2)

    if not os.path.exists(out_path):
        print(f"[FAIL] CSV not found: {out_path}")
        sys.exit(1)

    print(f"\n[2] Validating CSV format: {out_path}")
    errors = validate_submission(out_path)
    if errors:
        print(f"[FAIL] Validation ({len(errors)} issues):")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)
    print("    PASS: format valid")

    print(f"\n[3] Honeypot audit (top-100 vs {candidates_path})")
    audit = audit_top100(out_path, candidates_path)
    hp = audit["honeypots_in_top100"]
    cons = audit["consulting_in_top100"]
    print(f"    Top-100 rows: {audit['top_count']}")
    print(f"    Honeypots in top-100: {len(hp)}")
    print(f"    Consulting-only in top-100: {len(cons)}")
    if audit["missing_profiles"]:
        print(f"    [WARN] Missing profiles: {audit['missing_profiles'][:5]}")
    if hp:
        print(f"    [FAIL] Honeypot IDs: {hp}")
        sys.exit(1)
    print("    PASS: 0 honeypots in top-100")

    print("\n" + "=" * 60)
    print("ALL CHECKS PASSED")
    print("=" * 60)


if __name__ == "__main__":
    main()

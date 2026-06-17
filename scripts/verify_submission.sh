#!/usr/bin/env bash
# End-to-end hackathon verification: rank -> validate -> honeypot audit
set -euo pipefail
cd "$(dirname "$0")/.."
python verify_submission_full.py "$@"

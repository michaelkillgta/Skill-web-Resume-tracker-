# Use a lightweight Python base image
FROM python:3.11-slim

# Set working directory inside container
WORKDIR /app

# Copy dependency definition and install packages
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy core ranker logic and CLI entrypoint
COPY src/ /app/src/
COPY run_challenge.py /app/
COPY validate_submission.py /app/
COPY verify_submission_full.py /app/

# Default command format to execute ranking
# Organizers can override this by appending arguments, e.g.:
# docker run --rm -v /local/data:/data team-ranker --candidates /data/candidates.jsonl --out /data/submission.csv
ENTRYPOINT ["python", "run_challenge.py"]

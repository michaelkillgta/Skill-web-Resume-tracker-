import os

path = 'app/page.js'
if not os.path.exists(path):
    print("app/page.js not found.")
    exit(1)

content = open(path, encoding='utf-8').read()

# 1. Declare API_BASE at the top of the Home component
home_def = 'export default function Home() {'
if home_def in content and 'const API_BASE' not in content:
    replacement = home_def + '\n  const API_BASE = typeof window !== "undefined" ? `http://${window.location.hostname}:8000` : "http://127.0.0.1:8000";'
    content = content.replace(home_def, replacement)

# 2. Refactor all fetch calls
# We want to replace "http://127.0.0.1:8000/api/..." with `${API_BASE}/api/...`
content = content.replace('"http://127.0.0.1:8000/api/', '`${API_BASE}/api/')
# If there are trailing double quotes, we need to change them to backticks
# e.g., fetch("http://127.0.0.1:8000/api/candidates") -> fetch(`${API_BASE}/api/candidates`)
# We can do this with simple replacements
content = content.replace('Res = await fetch(`${API_BASE}/api/candidates");', 'Res = await fetch(`${API_BASE}/api/candidates`);')
content = content.replace('Res = await fetch(`${API_BASE}/api/graph");', 'Res = await fetch(`${API_BASE}/api/graph`);')
content = content.replace('res = await fetch(`${API_BASE}/api/models");', 'res = await fetch(`${API_BASE}/api/models`);')
content = content.replace('res = await fetch(`${API_BASE}/api/challenge/status");', 'res = await fetch(`${API_BASE}/api/challenge/status`);')
content = content.replace('fetch(`${API_BASE}/api/models/select",', 'fetch(`${API_BASE}/api/models/select`,')
content = content.replace('res = await fetch(`${API_BASE}/api/gmail/sync",', 'res = await fetch(`${API_BASE}/api/gmail/sync`,')
content = content.replace('res = await fetch(`${API_BASE}/api/challenge/results");', 'res = await fetch(`${API_BASE}/api/challenge/results`);')
content = content.replace('res = await fetch(`${API_BASE}/api/challenge/run",', 'res = await fetch(`${API_BASE}/api/challenge/run`,')
content = content.replace('res = await fetch(`${API_BASE}/api/upload",', 'res = await fetch(`${API_BASE}/api/upload`,')
content = content.replace('res = await fetch(`${API_BASE}/api/search",', 'res = await fetch(`${API_BASE}/api/search`,')
content = content.replace('res = await fetch(`${API_BASE}/api/reset",', 'res = await fetch(`${API_BASE}/api/reset`,')

# Also handle template literals:
# fetch(`http://127.0.0.1:8000/api/candidates/${candidateId}/review`
content = content.replace('`http://127.0.0.1:8000/api/candidates/', '`${API_BASE}/api/candidates/')

# Also handle the href in the download link:
# href="http://127.0.0.1:8000/api/challenge/results"
content = content.replace('href="http://127.0.0.1:8000/api/challenge/results"', 'href={`${API_BASE}/api/challenge/results`}')

open(path, 'w', encoding='utf-8').write(content)
print("page.js API base refactoring completed successfully!")

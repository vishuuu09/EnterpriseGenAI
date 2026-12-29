#!/usr/bin/powershell
# Set temp dir before running docker
$env:CLAUDE_CODE_TMPDIR = "D:\claude_temp"

# Change to project directory
cd "C:\Users\91918\EnterpriseGenAI"

# Start docker compose
docker compose up -d
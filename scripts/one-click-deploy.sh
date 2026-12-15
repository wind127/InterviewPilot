#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

echo "[1/4] Checking Docker..."
if ! command -v docker >/dev/null 2>&1; then
  echo "Docker was not found. Please install Docker Desktop / Docker Engine first." >&2
  exit 1
fi

env_example="apps/api/.env.example"
env_file="apps/api/.env"

echo "[2/4] Preparing backend .env..."
if [ ! -f "$env_file" ]; then
  cp "$env_example" "$env_file"
  echo "  Created apps/api/.env from .env.example"
fi

# Do not overwrite settings or persist secrets supplied in the environment.
if [ -z "${RETRO_API_KEY:-}" ] && ! grep -Eq '^[[:space:]]*RETRO_API_KEY[[:space:]]*=[[:space:]]*[^[:space:]#]' "$env_file"; then
  echo "RETRO_API_KEY is required. Please set it in apps/api/.env and rerun this script." >&2
  exit 1
fi

echo "[3/4] Starting containers (first run may take several minutes)..."
docker compose --env-file "$env_file" up -d --build

echo "[4/4] Done"
echo "  Web:  http://localhost:5173"
echo "  API:  http://localhost:8000"
echo "  Docs: http://localhost:8000/docs"
echo "  Stop: docker compose down"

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

# 固定 DeepSeek 网关与模型默认值。
grep -q '^RETRO_API_BASE=' "$env_file" && sed -i.bak "s#^RETRO_API_BASE=.*#RETRO_API_BASE=https://api.deepseek.com/v1#" "$env_file" || echo "RETRO_API_BASE=https://api.deepseek.com/v1" >> "$env_file"
grep -q '^RETRO_LLM_MODEL=' "$env_file" && sed -i.bak "s#^RETRO_LLM_MODEL=.*#RETRO_LLM_MODEL=deepseek-chat#" "$env_file" || echo "RETRO_LLM_MODEL=deepseek-chat" >> "$env_file"

if [ -n "${RETRO_API_KEY:-}" ]; then
  grep -q '^RETRO_API_KEY=' "$env_file" && sed -i.bak "s#^RETRO_API_KEY=.*#RETRO_API_KEY=${RETRO_API_KEY}#" "$env_file" || echo "RETRO_API_KEY=${RETRO_API_KEY}" >> "$env_file"
fi

rm -f "$env_file.bak"

if ! grep -Eq '^RETRO_API_KEY\s*=\s*\S+' "$env_file"; then
  echo "RETRO_API_KEY is required. Please set it in apps/api/.env and rerun this script." >&2
  exit 1
fi

echo "[3/4] Starting containers (first run may take several minutes)..."
docker compose up -d --build

echo "[4/4] Done"
echo "  Web:  http://localhost:5173"
echo "  API:  http://localhost:8000"
echo "  Docs: http://localhost:8000/docs"
echo "  Stop: docker compose down"

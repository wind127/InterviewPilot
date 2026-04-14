set shell := ["powershell.exe", "-NoProfile", "-Command"]

qa:
    python .github/skills/qa-tester/scripts/run_qa.py

regression:
    apps/api/.venv/Scripts/python scripts/run_real_recording_regression.py

demo:
    apps/api/.venv/Scripts/python scripts/capture_demo_assets.py

docker-up:
    docker compose up -d --build

docker-down:
    docker compose down

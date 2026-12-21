#!/usr/bin/env bash
# Usage: ./run.sh   -> http://localhost:8000  (UI)  |  http://localhost:8000/docs  (Swagger)
cd "$(dirname "$0")/backend" || exit 1
[ -f .env ] || cp .env.example .env
exec python -m uvicorn app.main:app --reload --port "${PORT:-8000}"

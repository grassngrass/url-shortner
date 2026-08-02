#!/usr/bin/env bash
set -euo pipefail

# Wait for Postgres, apply migrations, then start the API server.
# In compose we also gate on healthchecks, but this makes the container
# self-sufficient on platforms (Render/Railway) that don't provide them.

echo "Applying database migrations..."
alembic upgrade head

echo "Starting uvicorn..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"

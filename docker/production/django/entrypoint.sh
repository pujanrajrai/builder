#!/bin/sh
set -e

# Wait for Postgres before running anything.
python - <<'PY'
import os, sys, time
import psycopg
for _ in range(30):
    try:
        psycopg.connect(
            dbname=os.environ["POSTGRES_DB"], user=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"],
            host=os.environ.get("POSTGRES_HOST", "db"),
            port=os.environ.get("POSTGRES_PORT", "5432"), connect_timeout=3,
        ).close()
        sys.exit(0)
    except psycopg.OperationalError:
        print("Waiting for Postgres...", flush=True)
        time.sleep(2)
sys.exit("Postgres unavailable")
PY

exec "$@"

#!/bin/sh
# Ingest the mounted source folder, then serve. Ingestion is idempotent and re-runs every
# start, so dropping a new monthly Excel into ./source and restarting refreshes the data.
set -e

echo "[entrypoint] ingesting from source/ ..."
if python -m app.ingest; then
  echo "[entrypoint] ingest complete."
else
  echo "[entrypoint] WARNING: ingest failed (missing/empty source?). Starting API anyway;"
  echo "[entrypoint] the static/dynamic options will report 'no ingested data' until data exists."
fi

echo "[entrypoint] starting uvicorn on 0.0.0.0:8000 ..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000

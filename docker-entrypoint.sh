#!/bin/sh
# Apply database migrations, optionally seed demo data, then start the app.
set -e

echo "Running migrations..."
alembic upgrade head

if [ "${RUN_SEED:-false}" = "true" ]; then
  echo "Seeding demo data..."
  python -m scripts.seed
fi

if [ "${RUN_INGEST:-false}" = "true" ]; then
  # In the background: the app starts straight away, and the knowledge base is loaded as soon as
  # the embedding service is ready (the first time it downloads its model, which takes a while).
  echo "Knowledge base will be loaded in the background..."
  (python -m scripts.ingest || echo "Knowledge base was NOT loaded. See the messages above, then run: docker compose exec backend python -m scripts.ingest") &
fi

exec "$@"

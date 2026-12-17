#!/usr/bin/env bash
# Start the dedicated test stack (Mongo rs0 / Redis / Postgres) and block
# until every service is genuinely healthy. Used by CI and runnable locally.
set -euo pipefail

cd "$(dirname "$0")/../.."
COMPOSE="docker compose -f docker-compose.test.yml"

# mongodb/keyfile is gitignored (it is a cluster-auth secret), so a fresh
# checkout has none; without it Docker would bind-mount an empty directory.
# Generate a throwaway one only if missing -- never clobber a local one.
if [ ! -f mongodb/keyfile ]; then
  openssl rand -base64 756 | tr -d '\n' > mongodb/keyfile
  chmod 600 mongodb/keyfile
fi

# mongod drops to uid 999 before reading --keyFile. On a real Linux runner
# the file must be owned by that uid. Only done in CI so a developer's own
# keyfile (shared with the dev stack) is never re-owned.
if [ "${CI:-}" = "true" ]; then
  docker run --rm -v "$PWD/mongodb/keyfile:/k" "mongo:${MONGODB_VERSION:-8}" \
    chown 999:999 /k
fi

$COMPOSE up -d

# Wait on the long-running services (the init container is one-shot).
# mongodb-test's healthcheck only passes once rs0 has a PRIMARY.
if ! $COMPOSE up -d --wait --wait-timeout 180 mongodb-test redis-test postgres-test; then
  echo "Test stack did not become healthy in time:" >&2
  $COMPOSE ps -a >&2
  $COMPOSE logs --no-color >&2
  exit 1
fi

echo "Test stack is healthy."

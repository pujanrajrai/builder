#!/bin/sh
# Shared helpers. Sourced by local.sh / dev.sh / production.sh, which set:
#   APP_ENV       local | dev | production
#   COMPOSE_FILE  compose file to use
set -eu
cd "$(dirname "$0")/.."

export APP_ENV
export COMPOSE_PROJECT_NAME="builder-$APP_ENV"
COMPOSE="docker compose -f $COMPOSE_FILE"

if [ ! -f ".envs/.$APP_ENV" ]; then
  echo "Missing .envs/.$APP_ENV - copy .envs/.$APP_ENV.example and fill it in." >&2
  exit 1
fi
if [ ! -f ".envs/.$APP_ENV.sandbox" ]; then
  # The algorithm sandbox's only setting: a random token shared with the web app.
  umask 077
  printf 'SANDBOX_TOKEN=%s\n' "$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')" > ".envs/.$APP_ENV.sandbox"
  echo "==> Created .envs/.$APP_ENV.sandbox (algorithm sandbox token)"
fi

check_env() {
  if grep -q "replace-me" ".envs/.$APP_ENV"; then
    echo "!! .envs/.$APP_ENV still has replace-me placeholders. Generate values with:" >&2
    echo "   python3 -c 'import secrets; print(secrets.token_urlsafe(64))'" >&2
    exit 1
  fi
  if [ ! -f docker/production/nginx/certs/fullchain.pem ] || [ ! -f docker/production/nginx/certs/privkey.pem ]; then
    echo "!! TLS certs missing: docker/production/nginx/certs/{fullchain,privkey}.pem" >&2
    exit 1
  fi
}

manage() { $COMPOSE exec web python manage.py "$@"; }

# Rolling, near-zero-downtime deploy (dev/production).
#  1. build the new image while the old container keeps serving
#  2. run migrations (must be backward compatible)
#  3. start a new web container beside the old one and wait until healthy
#  4. drain the old one (gunicorn finishes in-flight requests), reload nginx
deploy() {
  check_env
  echo "==> Building image"
  $COMPOSE build migrate
  echo "==> Building + starting the algorithm sandbox"
  $COMPOSE up -d --build sandbox
  echo "==> Starting db + nginx"
  $COMPOSE up -d db nginx
  echo "==> Running migrations"
  $COMPOSE run --rm migrate

  OLD=$($COMPOSE ps -q web || true)
  if [ -z "$OLD" ]; then
    echo "==> First deploy: starting web"
    $COMPOSE up -d --no-deps --wait web
    echo "==> Deploy complete"
    return
  fi

  echo "==> Starting new web container beside the old one"
  $COMPOSE up -d --no-deps --no-recreate --scale web=2 web
  NEW=$($COMPOSE ps -q web | grep -v "$OLD" | head -n1)

  echo "==> Waiting for new container to become healthy"
  STATUS=starting
  for _ in $(seq 1 40); do
    STATUS=$(docker inspect -f '{{.State.Health.Status}}' "$NEW")
    [ "$STATUS" = healthy ] && break
    [ "$STATUS" = unhealthy ] && break
    sleep 2
  done
  if [ "$STATUS" != healthy ]; then
    echo "!! New container is $STATUS; rolling back (old one still serving)" >&2
    docker logs --tail 50 "$NEW" >&2 || true
    docker rm -f "$NEW" >/dev/null
    exit 1
  fi

  echo "==> Draining old container"
  # SIGTERM: gunicorn stops accepting (nginx instantly retries on the new
  # container) and finishes in-flight requests before exiting.
  docker stop -t 30 "$OLD" >/dev/null
  $COMPOSE exec -T nginx nginx -s reload >/dev/null 2>&1
  docker rm "$OLD" >/dev/null
  echo "==> Deploy complete"
}

usage() {
  cat <<USAGE
Usage: $0 <command> [args]

  up                       start the stack (local: with autoreload)
  down                     stop the stack
  build                    build images
  logs [service]           follow logs
  ps                       list containers
  shell                    Django shell
  manage <args...>         run any manage.py command
  migrate                  migrate shared + tenant schemas
  superuser                create a platform (public schema) superuser
  site <schema> <domain> [name]   create a tenant site
$EXTRA_USAGE
USAGE
}

run_common() {
  cmd="${1:-help}"; [ $# -gt 0 ] && shift
  case "$cmd" in
    down)      $COMPOSE down ;;
    build)     $COMPOSE build ;;
    logs)      $COMPOSE logs -f "$@" ;;
    ps)        $COMPOSE ps ;;
    shell)     manage shell ;;
    manage)    manage "$@" ;;
    superuser) manage createsuperuser ;;
    site)      manage create_site "$1" "$2" --name "${3:-$1}" ;;
    *)         usage; exit 1 ;;
  esac
}

#!/bin/sh
# dev: ./scripts/dev.sh deploy
APP_ENV=dev
COMPOSE_FILE=docker-compose.production.yml
EXTRA_USAGE="  deploy                   build + migrate + rolling restart (near-zero downtime)"
. "$(dirname "$0")/_common.sh"

cmd="${1:-help}"
case "$cmd" in
  up|deploy) deploy ;;
  migrate)   $COMPOSE run --rm migrate ;;
  *)         run_common "$@" ;;
esac

#!/bin/sh
# Local development: ./scripts/local.sh up
APP_ENV=local
COMPOSE_FILE=docker-compose.local.yml
EXTRA_USAGE="  reset-password [email] [password]   set admin password (random if omitted),
                           clear lockout, save to LOCAL_CREDENTIALS.md
  test [args]              run the test suite
  makemigrations [app]     create new migrations"
. "$(dirname "$0")/_common.sh"

write_credentials() {
  cat > LOCAL_CREDENTIALS.md <<CREDS
# Local credentials

> LOCAL ONLY. This file is git-ignored and never copied into Docker images.
> Never reuse these passwords on the dev server or production.

## Super admin portal

| | |
|---|---|
| URL | http://localhost:8000/portal/login/ |
| Email | \`$1\` |
| Password | \`$2\` |
| Last reset | $(date '+%Y-%m-%d %H:%M') |

**OTP code:** printed in the server output: \`./scripts/local.sh logs web\`
(emails are caught by Mailpit: http://localhost:8025)

**Reset password:** \`./scripts/local.sh reset-password\` (random) or
\`./scripts/local.sh reset-password $1 'your-new-password'\`

## Database (local Docker)

| | |
|---|---|
| Host | 127.0.0.1:5432 |
| Database / user / password | \`builder\` / \`builder\` / \`builder\` |
CREDS
}

cmd="${1:-help}"
case "$cmd" in
  up)             $COMPOSE up -d --build && echo "Platform: http://localhost:8000" ;;
  migrate)        $COMPOSE exec web sh -c "python manage.py migrate_schemas --shared && python manage.py migrate_schemas --tenant" ;;
  makemigrations) shift; manage makemigrations "$@" ;;
  test)           shift; manage test "$@" ;;
  reset-password)
    shift
    EMAIL="${1:-pujanr0809@gmail.com}"
    OUT=$($COMPOSE exec -T web python manage.py reset_password "$EMAIL" ${2:+--password "$2"})
    echo "$OUT" | grep -v '^PASSWORD='
    PW=$(echo "$OUT" | sed -n 's/^PASSWORD=//p')
    [ -n "$PW" ] || { echo "Reset failed" >&2; exit 1; }
    write_credentials "$EMAIL" "$PW"
    echo "Password: $PW"
    echo "Saved to LOCAL_CREDENTIALS.md"
    ;;
  *)              run_common "$@" ;;
esac

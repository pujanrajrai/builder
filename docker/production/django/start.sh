#!/bin/sh
set -e
exec gunicorn config.wsgi:application \
  --bind 0.0.0.0:8000 \
  --preload \
  --worker-tmp-dir /dev/shm \
  --worker-class gthread \
  --workers "${GUNICORN_WORKERS:-3}" \
  --threads "${GUNICORN_THREADS:-4}" \
  --timeout "${GUNICORN_TIMEOUT:-60}" \
  --graceful-timeout "${GUNICORN_GRACEFUL_TIMEOUT:-30}" \
  --keep-alive 5 \
  --max-requests 2000 --max-requests-jitter 200 \
  --access-logfile - --error-logfile -

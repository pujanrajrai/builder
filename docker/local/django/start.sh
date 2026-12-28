#!/bin/sh
set -e
python manage.py migrate_schemas --shared --noinput
python manage.py migrate_schemas --tenant --noinput
python manage.py ensure_public_tenant
exec python manage.py runserver 0.0.0.0:8000

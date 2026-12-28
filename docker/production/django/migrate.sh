#!/bin/sh
# Release step. Runs BEFORE new code takes traffic while old containers keep
# serving, so migrations must be backward compatible (expand -> deploy -> contract).
# Tenant schemas are migrated in parallel to keep releases fast.
set -e
python manage.py migrate_schemas --shared --noinput
python manage.py migrate_schemas --tenant --noinput --executor=multiprocessing
python manage.py ensure_public_tenant

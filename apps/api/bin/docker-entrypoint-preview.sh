#!/bin/bash
set -e

# Entrypoint for Autonoma preview environments.
#
# A preview gets one API container instead of the four (migrator, api, worker,
# beat) a real deployment runs, so this collapses them: migrate up front, then
# a Celery worker alongside gunicorn. Beat is deliberately left out — nothing a
# preview is tested for depends on scheduled tasks.

python manage.py wait_for_db
python manage.py migrate

celery -A plane worker -l info &

exec ./bin/docker-entrypoint-api.sh

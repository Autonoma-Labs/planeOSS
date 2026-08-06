#!/bin/bash
set -e

# Entrypoint for Autonoma preview environments.
#
# A preview gets one API container instead of the four (migrator, api, worker,
# beat) a real deployment runs, so this collapses them: migrate up front, then
# a Celery worker alongside gunicorn. Beat is deliberately left out — nothing a
# preview is tested for depends on scheduled tasks.

# `manage.py wait_for_db` does not actually wait: connections["default"] is lazy
# and never raises, so its loop exits on the first pass and migrate then crashes
# against a Postgres that is still starting. Force a real connection instead.
for _ in $(seq 1 60); do
	if python manage.py shell -c 'from django.db import connection; connection.ensure_connection()' >/dev/null 2>&1; then
		break
	fi
	echo "Waiting for database..."
	sleep 2
done

python manage.py migrate

celery -A plane worker -l info &

exec ./bin/docker-entrypoint-api.sh

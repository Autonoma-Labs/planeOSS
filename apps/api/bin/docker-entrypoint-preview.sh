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

# An instance starts life NOT set up, and every email/password and magic-link
# auth view refuses to serve while `is_setup_done` is false. The only thing that
# flips it is a human completing first-run setup in the god-mode admin app,
# which a preview does not deploy — so register the instance here and mark it
# set up, or nothing can sign in. docker-entrypoint-api.sh registers again below;
# that path only updates version fields and leaves this flag alone.
python manage.py register_instance "autonoma-preview"
python manage.py shell -c 'from plane.license.models import Instance; Instance.objects.update(is_setup_done=True)'

exec ./bin/docker-entrypoint-api.sh

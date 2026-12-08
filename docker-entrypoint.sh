#!/bin/sh
# /data is a bind mount (./data next to docker-compose.yml, HANDOVER §4.2), which Docker creates as root on a new
# server: hand it to the app user, then drop root for the actual process.
set -e
if [ "$(id -u)" = 0 ]; then
  mkdir -p /data
  chown app:app /data
  # setpriv keeps HOME=/root; libpq then fails on an SSL connection trying to read /root/.postgresql (production
  # uses sslmode=require), so give the app user its own home.
  export HOME=/app
  exec setpriv --reuid=app --regid=app --init-groups "$@"
fi
exec "$@"

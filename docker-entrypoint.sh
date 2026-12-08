#!/bin/sh
# /data is a bind mount (./data next to docker-compose.yml, HANDOVER §4.2), which Docker creates as root on a new
# server: hand it to the app user, then drop root for the actual process.
set -e
if [ "$(id -u)" = 0 ]; then
  mkdir -p /data
  chown app:app /data
  exec setpriv --reuid=app --regid=app --init-groups "$@"
fi
exec "$@"

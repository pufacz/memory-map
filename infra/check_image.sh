#!/usr/bin/env bash
# Usage: check_image.sh IMAGE COMMIT. Proves that the image starts and fails safely.
set -euo pipefail
image=$1 commit=$2

echo "Without settings the public image must not start"
if output=$(timeout 60 docker run --rm "$image" 2>&1); then
  echo "It started or stopped without an error"; exit 1
fi
grep -q "MEMORY_SITE_URL is missing" <<<"$output" || { echo "$output"; exit 1; }

echo "It must not run as root"
test "$(docker run --rm --entrypoint id "$image" -u)" = 10001

echo "In local mode it must answer with the right commit, within the planned memory"
name=memory-map-check
docker run -d --rm --name $name --memory 512m -e MEMORY_PUBLIC= -p 18000:8000 "$image" >/dev/null
trap 'docker logs $name; docker stop $name >/dev/null' EXIT
for _ in $(seq 60); do
  answer=$(curl -fs http://127.0.0.1:18000/health || true)
  [ -n "$answer" ] && break
  sleep 1
done
test "$answer" = "{\"commit\":\"$commit\"}"
test "$(curl -fs http://127.0.0.1:18000/memories)" = "[]"
echo "Image is fine"

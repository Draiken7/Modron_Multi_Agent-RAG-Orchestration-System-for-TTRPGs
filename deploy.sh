#!/bin/bash
# Runs on the server: builds the newest version, starts it, and goes back if it doesn't work.
# GitHub shows this output publicly, so it never prints the app's own logs.
set -euo pipefail
cd "$(dirname "$0")"

start() {
    docker rm -f modron > /dev/null 2>&1 || true
    docker run -d --name modron --network web --restart unless-stopped \
        -v "$PWD/app/.env:/modron/app/.env:ro" \
        -v modron-data:/modron/userdata \
        -e DATABASE_URI=sqlite:////modron/userdata/db.sqlite3 \
        "$1" > /dev/null
}

is_working() {
    for _ in {1..40}; do
        if docker exec modron python -c "import urllib.request as web; web.urlopen('http://localhost:8000', timeout=5)" > /dev/null 2>&1; then
            return 0
        fi
        sleep 3
    done
    return 1
}

echo "Building the new version..."
docker build -t modron:new .

echo "Starting it..."
if start modron:new && is_working; then
    docker tag modron:new modron:latest
    docker image prune -f > /dev/null
    echo "Done. The new version is live."
else
    echo "The new version did not start. Going back to the old one."
    start modron:latest
    exit 1
fi

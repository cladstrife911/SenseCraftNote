#!/usr/bin/env bash
# Create .env with a random ADMIN_TOKEN if needed, then build and start the app.
set -euo pipefail
cd "$(dirname "$0")"

# Docker Compose v2 ("docker compose"), else the older standalone "docker-compose".
if docker compose version >/dev/null 2>&1; then
  COMPOSE=(docker compose)
elif command -v docker-compose >/dev/null 2>&1; then
  COMPOSE=(docker-compose)
else
  echo "Docker Compose is not installed. On Ubuntu/Debian install it with one of:" >&2
  echo "  sudo apt install docker-compose-v2       # Docker from Ubuntu packages (docker.io)" >&2
  echo "  sudo apt install docker-compose-plugin   # Docker from Docker's own repository" >&2
  exit 1
fi

random_hex() {
  if command -v openssl >/dev/null 2>&1; then
    openssl rand -hex 24
  else
    head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n'
  fi
}

if [ -f .env ] && grep -Eq '^ADMIN_TOKEN=.+' .env; then
  echo "Using existing ADMIN_TOKEN from .env"
else
  token="$(random_hex)"
  # Keep any other settings already in .env, drop an empty ADMIN_TOKEN line.
  if [ -f .env ]; then
    grep -v '^ADMIN_TOKEN=' .env > .env.tmp || true
    mv .env.tmp .env
  fi
  echo "ADMIN_TOKEN=${token}" >> .env
  chmod 600 .env
  echo "Created ADMIN_TOKEN in .env. Keep it safe, it is needed to sign in to /admin:"
  echo
  echo "    ${token}"
  echo
fi

"${COMPOSE[@]}" up -d --build

echo
echo "SenseCraftNote is running:"
echo "  Messages:  http://localhost:8042/"
echo "  Admin:     http://localhost:8042/admin"
echo "  Canvas:    http://localhost:8042/api/latest"

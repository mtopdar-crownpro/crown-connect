#!/usr/bin/env bash
# One-time setup and deploy on Ubuntu 22.04. Run from the repository root: sudo bash deploy/setup-server.sh
set -euo pipefail
if ! command -v docker >/dev/null; then
  apt-get update -y
  apt-get install -y ca-certificates curl
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" > /etc/apt/sources.list.d/docker.list
  apt-get update -y
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
fi
if [ ! -f .env ]; then
  cp .env.example .env
  sed -i "s|^CC_JWT_SECRET=.*|CC_JWT_SECRET=$(openssl rand -hex 32)|" .env
  sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(openssl rand -hex 16)|" .env
  sed -i "s|^CC_CORS_ORIGINS=.*|CC_CORS_ORIGINS=[\"*\"]|" .env
  echo "Created .env with fresh secrets"
fi
docker compose up -d --build   # API on 127.0.0.1:${CC_API_PORT:-9100}; no public ports
sleep 8
docker compose exec -T api uv run --no-dev python -m app.seed
echo
echo "Done. Check: curl http://127.0.0.1:9100/health"
echo "Create an admin: docker compose exec api uv run --no-dev python -m app.seed --admin-email you@example.com --admin-password 'StrongPass'"

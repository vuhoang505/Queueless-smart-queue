#!/usr/bin/env bash
set -Eeuo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
env_file="$project_root/.env"

[[ -f "$env_file" ]] || { echo 'Thiếu .env; sao chép .env.example và cấu hình trước.' >&2; exit 1; }
if grep -q 'CHANGE_ME' "$env_file"; then
  echo '.env vẫn chứa CHANGE_ME; từ chối deploy.' >&2
  exit 1
fi

cd "$project_root"
docker compose config --quiet
docker compose build --pull
docker compose run --rm migrate alembic upgrade head
docker compose up --detach --remove-orphans
docker compose ps

echo 'Deploy command hoàn tất; hãy chạy health check và smoke test theo docs/deployment.md.'


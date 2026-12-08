#!/usr/bin/env bash
set -Eeuo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
env_file="$project_root/.env"

[[ -f "$env_file" ]] || { echo 'Thiếu .env; sao chép .env.example trước.' >&2; exit 1; }
if grep -q 'CHANGE_ME' "$env_file"; then
  echo '.env vẫn chứa CHANGE_ME; từ chối khởi động.' >&2
  exit 1
fi

cd "$project_root"
docker compose -f docker-compose.yml -f docker-compose.dev.yml up "$@"


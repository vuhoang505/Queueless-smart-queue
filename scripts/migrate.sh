#!/usr/bin/env bash
set -Eeuo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
revision="${1:-head}"

if [[ ! "$revision" =~ ^[A-Za-z0-9_-]+$ ]]; then
  echo 'Revision không hợp lệ.' >&2
  exit 2
fi

cd "$project_root"
docker compose run --rm migrate alembic -c alembic.ini upgrade "$revision"


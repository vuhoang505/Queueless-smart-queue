#!/usr/bin/env bash
set -Eeuo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
output_dir="${1:-$project_root/backups}"
mkdir -p -- "$output_dir"
output_dir="$(cd "$output_dir" && pwd)"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
target="$output_dir/queueless-$timestamp.dump"

cd "$project_root"
if ! docker compose exec -T db sh -c 'exec pg_dump --format=custom --no-owner --no-acl --username="$POSTGRES_USER" --dbname="$POSTGRES_DB"' >"$target"; then
  rm -f -- "$target"
  echo 'Backup thất bại.' >&2
  exit 1
fi

(cd "$output_dir" && sha256sum "$(basename "$target")" >"$(basename "$target").sha256")
chmod 0600 "$target" "$target.sha256"
echo "Backup đã tạo: $target"


#!/usr/bin/env bash
set -Eeuo pipefail

if [[ $# -ne 2 ]]; then
  echo 'Cách dùng: scripts/restore.sh /absolute/path/backup.dump expected_database_name' >&2
  exit 2
fi

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
backup_file="$1"
expected_database="$2"

[[ "$backup_file" = /* ]] || { echo 'Backup path phải là đường dẫn tuyệt đối.' >&2; exit 1; }
[[ -f "$backup_file" && "$backup_file" == *.dump ]] || { echo 'Không tìm thấy file .dump hợp lệ.' >&2; exit 1; }
[[ -f "$project_root/.env" ]] || { echo 'Thiếu .env.' >&2; exit 1; }

configured_database="$(sed -n 's/^POSTGRES_DB=//p' "$project_root/.env" | head -n 1)"
[[ -n "$configured_database" ]] || { echo 'Không đọc được POSTGRES_DB.' >&2; exit 1; }
[[ "$expected_database" == "$configured_database" ]] || { echo "Tên xác nhận không khớp: $configured_database" >&2; exit 1; }

echo "CẢNH BÁO: restore sẽ ghi đè dữ liệu trong database '$configured_database'."
read -r -p "Gõ chính xác tên database để tiếp tục: " confirmation
[[ "$confirmation" == "$configured_database" ]] || { echo 'Đã hủy.' >&2; exit 1; }

cd "$project_root"
docker compose exec -T db sh -c 'exec pg_restore --clean --if-exists --no-owner --no-acl --exit-on-error --username="$POSTGRES_USER" --dbname="$POSTGRES_DB"' <"$backup_file"
echo 'Restore hoàn tất; chạy migration check và smoke test ngay.'


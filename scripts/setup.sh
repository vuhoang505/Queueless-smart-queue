#!/usr/bin/env bash
set -Eeuo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
backend_path="$project_root/backend"
frontend_path="$project_root/frontend"

command -v python3 >/dev/null 2>&1 || { echo 'Thiếu python3 (yêu cầu Python 3.12).' >&2; exit 1; }
command -v npm >/dev/null 2>&1 || { echo 'Thiếu npm (khuyên dùng Node.js 22 LTS).' >&2; exit 1; }

if [[ ! -x "$backend_path/.venv/bin/python" ]]; then
  python3 -m venv "$backend_path/.venv"
fi

"$backend_path/.venv/bin/python" -m pip install --upgrade pip
"$backend_path/.venv/bin/python" -m pip install -e "$backend_path[dev]"

cd "$frontend_path"
if [[ -f package-lock.json ]]; then
  npm ci
else
  npm install
fi

echo 'Đã cài dependency cục bộ. Chưa khởi động dịch vụ.'


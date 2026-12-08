#!/usr/bin/env bash
set -Eeuo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
suite="${1:-all}"
backend_python="$project_root/backend/.venv/bin/python"

run_backend() {
  [[ -x "$backend_python" ]] || { echo 'Thiếu backend/.venv; chạy scripts/setup.sh trước.' >&2; exit 1; }
  (cd "$project_root/backend" && "$backend_python" -m pytest --cov=app --cov-report=term-missing)
}

run_frontend() {
  (cd "$project_root/frontend" && npm run test -- --run && npm run build)
}

run_e2e() {
  (cd "$project_root/frontend" && npm run test:e2e)
}

case "$suite" in
  backend) run_backend ;;
  frontend) run_frontend ;;
  e2e) run_e2e ;;
  all) run_backend; run_frontend; run_e2e ;;
  *) echo 'Cách dùng: scripts/test.sh [all|backend|frontend|e2e]' >&2; exit 2 ;;
esac


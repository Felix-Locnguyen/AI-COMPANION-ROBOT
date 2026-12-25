#!/usr/bin/env bash
# stop.sh — dừng backend/MCP/frontend (pid trước, fallback theo pattern) + xiaozhi/bridge (docker compose stop)
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

kill_pid() { # $1 = tên service, $2 = pattern fallback khi pid file mất/thiếu
  local f="$ROOT/logs/$1.pid"
  if [ -f "$f" ] && kill "$(cat "$f")" 2>/dev/null; then
    echo "stop $1 (pid)"
  elif pgrep -f "$2" >/dev/null 2>&1; then
    pkill -f "$2"; echo "stop $1 (pattern)"
  else
    echo "$1 không chạy"
  fi
}

kill_pid backend  'uvicorn app.main:app'
kill_pid mcp      'python tools.py'
kill_pid frontend 'node .*frontend/node_modules/.bin/vite'
rm -f "$ROOT"/logs/*.pid

docker compose -f "$ROOT/deploy/xiaozhi-server/docker-compose.yml" stop
echo "Docker (searxng/pg) vẫn chạy — muốn tắt: docker stop searxng ai-companion-postgres"

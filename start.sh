#!/usr/bin/env bash
# start.sh — khởi động toàn bộ: Docker (pg, searxng, xiaozhi, bridge) → backend → MCP → frontend
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOGS="$ROOT/logs"; mkdir -p "$LOGS"

up()   { ss -ltn 2>/dev/null | grep -q ":$1 "; }               # cổng đang lắng nghe?
waitp(){ for _ in $(seq 1 30); do up "$1" && return 0; sleep 1; done; return 1; }

# 1) Docker — compose có restart:always nên chỉ cần ensure chạy
echo "▸ Docker: xiaozhi + bridge..."
docker compose -f "$ROOT/deploy/xiaozhi-server/docker-compose.yml" up -d
docker start searxng ai-companion-postgres >/dev/null 2>&1 || true

# 2) Backend :8001 (0.0.0.0 — bridge trong container nối qua host.docker.internal)
echo "▸ Backend :8001..."
if up 8001; then echo "  đã chạy"
else
  (cd "$ROOT/backend" && CORS_ORIGINS='http://localhost:5173,http://127.0.0.1:5173' \
    nohup "$ROOT/.venv/bin/python" -m uvicorn app.main:app --host 0.0.0.0 --port 8001 \
    > "$LOGS/backend.log" 2>&1 & echo $! > "$LOGS/backend.pid")
  waitp 8001 && echo "  ✅" || echo "  ❌ xem $LOGS/backend.log"
fi

# 3) TTS local (Piper ONNX) :8021 — bridge gọi cho web chat
echo "▸ TTS :8021..."
if up 8021; then echo "  đã chạy"
else
  (cd "$ROOT/tts_server" && nohup .venv/bin/python server.py \
    > "$LOGS/tts.log" 2>&1 & echo $! > "$LOGS/tts.pid")
  waitp 8021 && echo "  ✅" || echo "  ❌ xem $LOGS/tts.log"
fi

# 4) MCP :8020 — PHẢI trước tin nhắn chat đầu (xiaozhi init MCP lúc WS hello)
echo "▸ MCP :8020..."
if up 8020; then echo "  đã chạy"
else
  (cd "$ROOT/mcp_server" && set -a && . "$ROOT/backend/.env" && set +a && \
    nohup uv run python tools.py > "$LOGS/mcp.log" 2>&1 & echo $! > "$LOGS/mcp.pid")
  waitp 8020 && echo "  ✅" || echo "  ❌ xem $LOGS/mcp.log"
fi

# 4) Frontend :5173
echo "▸ Frontend :5173..."
if up 5173; then echo "  đã chạy"
else
  (cd "$ROOT/frontend" && nohup npm run dev -- --host 127.0.0.1 \
    > "$LOGS/frontend.log" 2>&1 & echo $! > "$LOGS/frontend.pid")
  waitp 5173 && echo "  ✅" || echo "  ❌ xem $LOGS/frontend.log"
fi

# 5) Mika — chỉ check (app chạy trên phone, không mở từ đây được)
MIKA_URL="$(grep -m1 '^MIKA_BASE_URL=' "$ROOT/backend/.env" | cut -d= -f2-)"
echo "▸ Mika: $MIKA_URL"
curl -sf -m 2 -o /dev/null "$MIKA_URL" \
  && echo "  ✅ phone online" \
  || echo "  ⚠️ offline — mở app Mika trên phone (tool mika_control sẽ fail nếu phone tắt)"

# 5b) Chờ bridge nghe cổng — container vừa khởi động từ `docker compose up -d`
waitp 8010 || echo "  ⚠️ bridge :8010 chưa lên — xem: docker logs xiaozhi-bridge"

# 6) Health tổng hợp
echo "── Kiểm tra ──"
for url in "http://127.0.0.1:8001" "http://127.0.0.1:8010" "http://127.0.0.1:8888" \
           "http://127.0.0.1:5173" "http://127.0.0.1:8020/mcp" "http://127.0.0.1:8021/health"; do
  code=$(curl -s -o /dev/null -w '%{http_code}' -m 3 "$url" 2>/dev/null)
  echo "  $url → $code"
done
echo "Done. Mở http://localhost:5173 — log: $LOGS/"

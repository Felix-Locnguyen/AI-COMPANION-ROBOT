"""GĐ4.5 — OpenAI-compatible gateway: xiaozhi → Curb → hãng LLM đang chọn trong dropdown.

- Auth: Bearer XIAOZHI_GATEWAY_TOKEN (fail-closed khi token chưa set).
- Nguồn não duy nhất: users.active_model_id (PATCH settings ghi vào đó) — field `model`
  trong request bị BỎ QUA.
- Passthrough nguyên văn messages/tools/stream — KHÔNG đụng parse_ai_reply/agent loop.
"""
import hmac
import json
import logging
import time

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.seed import get_default_user
from app.db.session import get_db
from app.models import AiModel, AiProvider
from app.services import key_service
from app.services.providers import factory

router = APIRouter()
logger = logging.getLogger("gateway")

# Hãng không nằm trong OPENAI_COMPATIBLE nhưng có endpoint OpenAI-compat
_OPENAI_COMPAT_EXTRA = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "openai": "https://api.openai.com/v1",
}


def _err(status: int, message: str, type_: str = "invalid_request_error",
         code: str | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={
        "error": {"message": message, "type": type_, "code": code}
    })


def _authorized(request: Request) -> bool:
    token = get_settings().xiaozhi_gateway_token
    if not token:
        return False  # fail-closed: chưa set token → không ai đi qua được
    auth = request.headers.get("authorization", "")
    if not auth.startswith("Bearer "):
        return False
    return hmac.compare_digest(auth.removeprefix("Bearer ").strip(), token)


def _resolve(db: Session) -> tuple[str, str, str | None] | JSONResponse:
    settings = get_settings()
    user = get_default_user(db)
    if user is None or user.active_model_id is None:
        return _err(400, "Chưa chọn model active — bấm Đổi Não rồi PATCH settings",
                    code="no_active_model")
    model = db.scalar(
        select(AiModel).join(AiProvider, AiModel.provider_id == AiProvider.id)
        .where(AiModel.id == user.active_model_id, AiModel.is_active.is_(True))
    )
    if model is None:
        return _err(400, f"Active model {user.active_model_id} không tồn tại/inactive",
                    code="no_active_model")
    provider = model.provider

    # base_url: DB ưu tiên, không có thì map known
    if provider.name == "ollama":
        base = (provider.base_url or settings.ollama_base_url).rstrip("/")
        if not base.endswith("/v1"):
            base += "/v1"
    elif provider.name in _OPENAI_COMPAT_EXTRA:
        base = (provider.base_url or _OPENAI_COMPAT_EXTRA[provider.name]).rstrip("/")
    elif provider.name in factory.OPENAI_COMPATIBLE:
        base = (provider.base_url or factory.OPENAI_COMPATIBLE[provider.name][0]).rstrip("/")
    else:
        return _err(502, f"Provider {provider.name} không hỗ trợ OpenAI gateway",
                    type_="server_error", code="provider_unsupported")

    try:
        key = None if provider.name == "ollama" else key_service.resolve_key(
            db, user, provider.name)
    except Exception as e:  # KeyCryptoError
        return _err(500, f"Giải mã key lỗi: {e}", type_="server_error",
                    code="key_error")
    if provider.name != "ollama" and not key:
        return _err(500, f"Provider {provider.name} chưa có key",
                    type_="server_error", code="missing_key")

    return f"{base}/chat/completions", model.name, key


def _client() -> httpx.AsyncClient:
    """Tách riêng để test mock (httpx.MockTransport)."""
    return httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0))


@router.post("/v1/chat/completions")
async def chat_completions(request: Request, db: Session = Depends(get_db)):
    if not _authorized(request):
        return _err(403, "Invalid token", code="invalid_api_key")

    try:
        body = await request.json()
    except Exception:
        return _err(400, "Body phải là JSON hợp lệ", code="invalid_body")
    if not isinstance(body, dict):
        return _err(400, "Body phải là JSON object", code="invalid_body")

    resolved = _resolve(db)
    if isinstance(resolved, JSONResponse):
        return resolved
    url, upstream_model, key = resolved

    # Dropdown là nguồn duy nhất — bỏ model trong request
    body["model"] = upstream_model
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"

    want_stream = bool(body.get("stream"))
    started = time.monotonic()
    client = _client()
    try:
        upstream_req = client.build_request("POST", url, json=body, headers=headers)
        up = await client.send(upstream_req, stream=True)
    except httpx.HTTPError as e:
        await client.aclose()
        logger.warning("gateway upstream lỗi %s: %s", url, e)
        return _err(502, f"Không kết nối được upstream: {e}", type_="server_error",
                    code="upstream_unreachable")

    elapsed_ms = int((time.monotonic() - started) * 1000)

    if up.status_code >= 400:
        raw = await up.aread()
        await up.aclose()
        await client.aclose()
        try:
            parsed = json.loads(raw)
            if not isinstance(parsed, dict) or "error" not in parsed:
                raise ValueError
        except Exception:
            parsed = {"error": {"message": raw.decode("utf-8", "replace")[:500],
                                "type": "upstream_error",
                                "code": f"upstream_{up.status_code}"}}
        logger.warning("gateway %s → %d (%dms) %s", upstream_model, up.status_code,
                       elapsed_ms, json.dumps(parsed.get("error", {}))[:200])
        return JSONResponse(status_code=up.status_code, content=parsed)

    if want_stream:
        async def gen():
            try:
                # aiter_BYTES (đã giải nén) — aiter_RAW giữ nguyên gzip của Google mà
                # KHÔNG forward content-encoding → client decode 0x8b lỗi utf-8
                async for chunk in up.aiter_bytes():
                    yield chunk
            finally:
                await up.aclose()
                await client.aclose()

        logger.info("gateway stream %s ← %s (%dms)", upstream_model, url, elapsed_ms)
        return StreamingResponse(
            gen(), status_code=200,
            media_type=up.headers.get("content-type", "text/event-stream"),
        )

    raw = await up.aread()
    await up.aclose()
    await client.aclose()
    usage = None
    try:
        usage = json.loads(raw).get("usage")
    except Exception:
        pass
    logger.info("gateway %s ← %s (%dms) usage=%s", upstream_model, url, elapsed_ms,
                json.dumps(usage) if usage else None)
    return Response(content=raw,
                    media_type=up.headers.get("content-type", "application/json"))

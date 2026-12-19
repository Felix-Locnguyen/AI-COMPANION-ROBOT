"""HTTP helpers để kiểm tra và kích hoạt điện thoại Mika."""
from fastapi import APIRouter, HTTPException

from app.core.config import get_settings
from app.services.mika.client import MikaError, get_client

router = APIRouter()


def _require_client():
    if not get_settings().mika_enabled:
        raise HTTPException(status_code=404, detail="Tính năng Mika đã tắt")
    client = get_client()
    if client is None:
        raise HTTPException(status_code=503, detail="Chưa cấu hình MIKA_BASE_URL/MIKA_TOKEN")
    return client


@router.get("/mika/status")
async def mika_status():
    client = _require_client()
    try:
        info = await client.info()
        state = await client.device_state()
        return {"ok": True, "info": info, "device": state}
    except MikaError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/mika/wake")
async def mika_wake():
    client = _require_client()
    try:
        return {"ok": True, "device": await client.wake_device()}
    except MikaError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

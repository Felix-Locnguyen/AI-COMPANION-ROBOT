import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

# Uvicorn mặc định CHỈ ghi WARNING+ của app logger → thêm root handler để
# các log INFO (SearXNG OK, Mika OK, waterfall, trigger…) hiện khi chạy uvicorn.
logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s %(name)s: %(message)s",
)

from app.api import chat as chat_api
from app.api import conversations as conversations_api
from app.api import memory as memory_api
from app.api import mika as mika_api
from app.api import models as models_api
from app.api import providers as providers_api
from app.api import runs as runs_api
from app.api import tasks as tasks_api
from app.api import training as training_api
from app.api import triggers as triggers_api
from app.api import usage as usage_api
from app.api import voice as voice_api
from app.core.config import get_settings
from app.core.errors import BudgetExceeded, ModelUnavailableError, NotFoundError

settings = get_settings()
logger = logging.getLogger("app.startup")


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Health-check SearXNG lúc khởi động — KHÔNG crash nếu down (§4/§2):
    web_search sẽ báo lỗi rõ khi được gọi thay vì app chết từ đầu.
    + Job worker (WP-05) — tắt bằng JOBS_WORKER_ENABLED=false (test dùng)."""
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            res = await client.get(
                f"{settings.searxng_base_url.rstrip('/')}/search?q=ping&format=json"
            )
            res.raise_for_status()
        logger.info("SearXNG OK (%s)", settings.searxng_base_url)
    except Exception as e:
        logger.warning(
            "SearXNG không phản hồi (%s): %s — web_search sẽ báo lỗi rõ khi dùng",
            settings.searxng_base_url, e,
        )
    # Probe Mika (phone) khi boot — KHÔNG crash nếu phone ngủ/off (như SearXNG);
    # tắt bằng MIKA_STARTUP_PROBE=false (test dùng).
    if settings.mika_startup_probe:
        try:
            from app.services.mika.client import get_client
            client = get_client(timeout=3.0)
            if client is None:
                logger.info(
                    "Mika: chưa cấu hình (MIKA_BASE_URL/MIKA_TOKEN) — "
                    "tool phone_control sẽ bị ẩn"
                )
            else:
                info = await client.info()
                logger.info(
                    "Mika OK (%s, server v%s) — phone_control sẵn sàng",
                    settings.mika_base_url, info.get("server_version", "?"),
                )
        except Exception as e:
            logger.warning(
                "Mika không phản hồi (%s): %s — phone_control sẽ báo lỗi khi dùng "
                "(phone cần awake + Connect through Wi-Fi bật)",
                settings.mika_base_url, e,
            )
    worker_task = None
    if settings.jobs_worker_enabled:
        from app.services.jobs.worker import start_worker
        worker_task = start_worker()
    trigger_task = None
    if settings.trigger_scheduler_enabled:
        from app.services.triggers.scheduler import start_scheduler
        trigger_task = start_scheduler()
    from app.services.channels.telegram import start_telegram, stop_telegram
    telegram_task = start_telegram()            # None nếu chưa có token (G4)
    yield
    if worker_task is not None:
        from app.services.jobs.worker import stop_worker
        await stop_worker(worker_task)
    if trigger_task is not None:
        from app.services.triggers.scheduler import stop_scheduler
        await stop_scheduler(trigger_task)
    await stop_telegram(telegram_task)


app = FastAPI(title="Cube-Bot MK1 API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", include_in_schema=False)
@app.get("/api/health", include_in_schema=False)
def health():
    """Endpoint kiểm tra API đang hoạt động; hỗ trợ cả path cũ và path API."""
    return {"status": "ok"}


@app.exception_handler(NotFoundError)
async def not_found_handler(request: Request, exc: NotFoundError):
    return JSONResponse(status_code=404, content={"detail": exc.detail})


@app.exception_handler(ModelUnavailableError)
async def model_unavailable_handler(request: Request, exc: ModelUnavailableError):
    return JSONResponse(status_code=400, content={"detail": exc.detail})


@app.exception_handler(BudgetExceeded)
async def budget_exceeded_handler(request: Request, exc: BudgetExceeded):
    """WP-06: vượt ngân sách → 400 rõ ràng (trước khi gọi provider)."""
    return JSONResponse(status_code=400, content={"detail": exc.detail})


app.include_router(chat_api.router, prefix="/api", tags=["chat"])
app.include_router(conversations_api.router, prefix="/api", tags=["conversations"])
app.include_router(models_api.router, prefix="/api", tags=["models"])
app.include_router(training_api.router, prefix="/api", tags=["training"])
app.include_router(providers_api.router, prefix="/api", tags=["providers"])
app.include_router(voice_api.router, prefix="/api", tags=["voice"])
app.include_router(tasks_api.router, prefix="/api", tags=["tasks"])
app.include_router(runs_api.router, prefix="/api", tags=["runs"])
app.include_router(usage_api.router, prefix="/api", tags=["usage"])
app.include_router(memory_api.router, prefix="/api", tags=["memory"])
app.include_router(mika_api.router, prefix="/api", tags=["mika"])
app.include_router(triggers_api.router, prefix="/api", tags=["triggers"])

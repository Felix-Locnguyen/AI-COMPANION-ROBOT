import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

# Uvicorn mặc định CHỈ ghi WARNING+ của app logger → thêm root handler để
# log INFO (gateway request, waterfall…) hiện khi chạy uvicorn.
logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s %(name)s: %(message)s",
)

from app.api import gateway as gateway_api
from app.api import models as models_api
from app.api import providers as providers_api
from app.core.config import get_settings
from app.core.errors import ModelUnavailableError, NotFoundError

settings = get_settings()

app = FastAPI(title="Cube-Bot MK1 API", version="0.1.0")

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


app.include_router(models_api.router, prefix="/api", tags=["models"])
app.include_router(providers_api.router, prefix="/api", tags=["providers"])
# GĐ4.5 — gateway OpenAI: KHÔNG prefix /api (xiaozhi gọi /v1/chat/completions)
app.include_router(gateway_api.router, tags=["gateway"])

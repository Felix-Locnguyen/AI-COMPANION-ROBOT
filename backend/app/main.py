from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import chat as chat_api
from app.api import conversations as conversations_api
from app.api import models as models_api
from app.api import providers as providers_api
from app.api import training as training_api
from app.api import voice as voice_api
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


@app.exception_handler(NotFoundError)
async def not_found_handler(request: Request, exc: NotFoundError):
    return JSONResponse(status_code=404, content={"detail": exc.detail})


@app.exception_handler(ModelUnavailableError)
async def model_unavailable_handler(request: Request, exc: ModelUnavailableError):
    return JSONResponse(status_code=400, content={"detail": exc.detail})


app.include_router(chat_api.router, prefix="/api", tags=["chat"])
app.include_router(conversations_api.router, prefix="/api", tags=["conversations"])
app.include_router(models_api.router, prefix="/api", tags=["models"])
app.include_router(training_api.router, prefix="/api", tags=["training"])
app.include_router(providers_api.router, prefix="/api", tags=["providers"])
app.include_router(voice_api.router, prefix="/api", tags=["voice"])

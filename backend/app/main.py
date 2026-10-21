# SQLite patch for ChromaDB (must be first)
import app.core.sqlite_patch

import time
import socket
import sys
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.logging import setup_logging, get_logger
from app.core.exceptions import (
    AppException,
    app_exception_handler,
    http_exception_handler,
    validation_exception_handler,
    generic_exception_handler,
)
from app.db.init_db import initialize_database, shutdown_database
from app.api.v1 import (
    health_router,
    auth_router,
    settings_router,
    knowledge_base_router,
    document_router,
    chat_router,
)
from pydantic import ValidationError
from fastapi import HTTPException

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    logger.info("Starting application...")
    await initialize_database()
    logger.info("Application started")
    yield
    logger.info("Shutting down application...")
    await shutdown_database()
    logger.info("Application shut down")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Enterprise Local RAG QA Assistant API",
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
    openapi_url="/openapi.json" if settings.debug else None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"] if not settings.debug else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    """简单的基于IP的速率限制：每分钟60次请求"""
    client_ip = request.client.host if request.client else "unknown"
    path = request.url.path
    # 跳过健康检查和静态资源
    if "/health/" in path or path == "/" or "/docs" in path or "/openapi" in path:
        return await call_next(request)

    import time
    cache = getattr(app.state, "_rate_cache", {})
    now = time.time()
    key = f"{client_ip}:{int(now / 60)}"
    cache[key] = cache.get(key, 0) + 1
    app.state._rate_cache = cache

    if cache[key] > 120:
        return JSONResponse(
            status_code=429,
            content={"success": False, "error": {"code": "RATE_LIMIT", "message": "请求过于频繁，请稍后再试"}},
        )

    return await call_next(request)

app.add_exception_handler(AppException, app_exception_handler)
app.add_exception_handler(HTTPException, http_exception_handler)
app.add_exception_handler(ValidationError, validation_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = (time.time() - start_time) * 1000
    logger.info(
        "Request completed",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "latency_ms": round(process_time, 2),
        },
    )
    return response


app.include_router(health_router, prefix=settings.api_prefix)
app.include_router(auth_router, prefix=settings.api_prefix)
app.include_router(settings_router, prefix=settings.api_prefix)
app.include_router(knowledge_base_router, prefix=settings.api_prefix)
app.include_router(document_router, prefix=settings.api_prefix)
app.include_router(chat_router, prefix=settings.api_prefix)


@app.get("/")
async def root() -> dict:
    return {
        "success": True,
        "data": {
            "name": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs" if settings.debug else "disabled",
        },
    }


def run_server():
    """Run the application with proper socket options."""
    import uvicorn
    import socket
    import sys
    
    # On Windows, set SO_REUSEADDR before the socket is created
    if sys.platform == "win32":
        temp_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        temp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        temp_sock.close()
    
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
        reload=False,
        loop="asyncio",
    )


if __name__ == "__main__":
    run_server()
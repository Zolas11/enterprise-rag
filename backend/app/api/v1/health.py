from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
import time

from app.api.deps import get_db
from app.core.config import settings
from app.core.logging import get_logger

router = APIRouter(tags=["health"])
logger = get_logger(__name__)


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)) -> dict:
    start_time = time.time()
    
    db_status = "healthy"
    db_latency = 0
    
    try:
        db_start = time.time()
        await db.execute(text("SELECT 1"))
        db_latency = (time.time() - db_start) * 1000
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        db_status = "unhealthy"
    
    total_latency = (time.time() - start_time) * 1000
    
    return {
        "success": True,
        "data": {
            "status": "healthy" if db_status == "healthy" else "degraded",
            "version": settings.app_version,
            "environment": "development" if settings.debug else "production",
            "checks": {
                "database": {
                    "status": db_status,
                    "latency_ms": round(db_latency, 2),
                },
            },
            "latency_ms": round(total_latency, 2),
        },
    }


@router.get("/health/live")
async def liveness_check() -> dict:
    return {
        "success": True,
        "data": {
            "status": "alive",
        },
    }


@router.get("/health/ready")
async def readiness_check(db: AsyncSession = Depends(get_db)) -> dict:
    try:
        await db.execute(text("SELECT 1"))
        return {
            "success": True,
            "data": {
                "status": "ready",
            },
        }
    except Exception as e:
        logger.error(f"Readiness check failed: {e}")
        return {
            "success": False,
            "data": {
                "status": "not_ready",
                "reason": str(e),
            },
        }
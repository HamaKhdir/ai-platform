import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.db.session import SessionLocal

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
async def readyz():
    try:
        async with SessionLocal() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        # وردەکاری هەڵەکە تەنها لە لۆگی ناوخۆدا دەنووسرێت
        logger.exception("readiness check failed: database unreachable")
        # لە وەڵامی دەرەوەدا هیچ وردەکارییەک ناگەڕێتەوە (سکیوریتی)
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "database": "down"},
        )
    return {"status": "ready", "database": "up"}

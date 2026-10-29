import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from redis.asyncio import Redis

from app.api.admin import router as admin_router
from app.api.ask import router as ask_router
from app.api.audit import router as audit_router
from app.api.auth import router as auth_router
from app.api.documents import router as documents_router
from app.api.health import router as health_router
from app.api.logout import router as logout_router
from app.api.me import router as me_router
from app.api.search import router as search_router
from app.api.token_refresh import router as refresh_router
from app.api.usage import router as usage_router
from app.core.config import get_settings
from app.core.embedding import Embedder, FakeEmbedder, OpenAIEmbedder
from app.core.filestore import FileStore, LocalFileStore
from app.core.llm import LLM, FakeLLM, OpenAILLM
from app.core.logging import setup_logging
from app.core.middleware import RequestIdMiddleware
from app.core.purge import purge_loop
from app.db.session import SessionLocal, admin_engine, engine

settings = get_settings()
setup_logging(settings.log_level)
logger = logging.getLogger(__name__)


def make_embedder() -> Embedder:
    if settings.embedder_provider == "fake":
        logger.warning("using the FAKE embedder: search results are meaningless")
        return FakeEmbedder()
    return OpenAIEmbedder(
        settings.openai_api_key.get_secret_value(),
        settings.openai_base_url,
        settings.openai_embedding_model,
    )


def make_file_store() -> FileStore:
    if settings.file_store == "azure":
        raise NotImplementedError("azure file store is not implemented yet")
    logger.warning("using the LOCAL file store: not for production")
    return LocalFileStore(settings.file_store_path)


def make_llm() -> LLM:
    if settings.llm_provider == "fake":
        logger.warning("using the FAKE llm: answers are meaningless")
        return FakeLLM()
    return OpenAILLM(
        settings.openai_api_key.get_secret_value(),
        settings.openai_base_url,
        settings.llm_model,
        settings.llm_max_output_tokens,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("application starting (log_level=%s)", settings.log_level)
    app.state.redis = Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        password=settings.redis_password.get_secret_value(),
        db=settings.redis_db,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
    app.state.embedder = make_embedder()
    app.state.llm = make_llm()
    app.state.files = make_file_store()
    purge_task = None
    if settings.purge_enabled:
        purge_task = asyncio.create_task(
            purge_loop(app.state.redis, SessionLocal, settings.purge_interval_seconds)
        )
    yield
    logger.info("application shutting down")
    if purge_task is not None:
        purge_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await purge_task
    await app.state.redis.aclose()
    await engine.dispose()
    await admin_engine.dispose()


app = FastAPI(title="AI Platform API", version="0.1.0", lifespan=lifespan)
app.add_middleware(RequestIdMiddleware)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(me_router)
app.include_router(documents_router)
app.include_router(search_router)
app.include_router(ask_router)
app.include_router(usage_router)
app.include_router(audit_router)
app.include_router(logout_router)
app.include_router(refresh_router)

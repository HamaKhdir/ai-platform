import logging

from app.core.config import get_settings
from app.core.embedding import Embedder, FakeEmbedder, OpenAIEmbedder
from app.core.filestore import FileStore, LocalFileStore
from app.core.llm import LLM, FakeLLM, OpenAILLM

logger = logging.getLogger(__name__)


def make_embedder() -> Embedder:
    settings = get_settings()
    if settings.embedder_provider == "fake":
        logger.warning("using the FAKE embedder: search results are meaningless")
        return FakeEmbedder()
    return OpenAIEmbedder(
        settings.openai_api_key.get_secret_value(),
        settings.openai_base_url,
        settings.openai_embedding_model,
    )


def make_file_store() -> FileStore:
    settings = get_settings()
    if settings.file_store == "azure":
        raise NotImplementedError("azure file store is not implemented yet")
    logger.warning("using the LOCAL file store: not for production")
    return LocalFileStore(settings.file_store_path)


def make_llm() -> LLM:
    settings = get_settings()
    if settings.llm_provider == "fake":
        logger.warning("using the FAKE llm: answers are meaningless")
        return FakeLLM()
    return OpenAILLM(
        settings.openai_api_key.get_secret_value(),
        settings.openai_base_url,
        settings.llm_model,
        settings.llm_max_output_tokens,
    )


def make_redis_settings():
    from arq.connections import RedisSettings

    s = get_settings()
    return RedisSettings(
        host=s.redis_host, port=s.redis_port, database=s.redis_db,
        password=s.redis_password.get_secret_value(),
    )

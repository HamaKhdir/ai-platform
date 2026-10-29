from types import SimpleNamespace

from app.core import factories
from app.core.embedding import FakeEmbedder, OpenAIEmbedder


def _settings(provider):
    return SimpleNamespace(
        embedder_provider=provider,
        openai_api_key=SimpleNamespace(get_secret_value=lambda: "k"),
        openai_base_url="https://example.invalid/v1",
        openai_embedding_model="m",
    )


def test_fake_provider_gives_fake_embedder(monkeypatch):
    monkeypatch.setattr(factories, "get_settings", lambda: _settings("fake"))
    assert isinstance(factories.make_embedder(), FakeEmbedder)


def test_openai_provider_gives_openai_embedder(monkeypatch):
    monkeypatch.setattr(factories, "get_settings", lambda: _settings("openai"))
    e = factories.make_embedder()
    assert isinstance(e, OpenAIEmbedder)
    assert e.model_name == "m"

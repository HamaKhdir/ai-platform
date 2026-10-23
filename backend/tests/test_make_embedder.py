from types import SimpleNamespace

from app import main
from app.core.embedding import FakeEmbedder, OpenAIEmbedder


def _settings(provider):
    return SimpleNamespace(
        embedder_provider=provider,
        openai_api_key=SimpleNamespace(get_secret_value=lambda: "k"),
        openai_base_url="https://example.invalid/v1",
        openai_embedding_model="m",
    )


def test_fake_provider_gives_fake_embedder(monkeypatch):
    monkeypatch.setattr(main, "settings", _settings("fake"))
    assert isinstance(main.make_embedder(), FakeEmbedder)


def test_openai_provider_gives_openai_embedder(monkeypatch):
    monkeypatch.setattr(main, "settings", _settings("openai"))
    e = main.make_embedder()
    assert isinstance(e, OpenAIEmbedder)
    assert e.model_name == "m"

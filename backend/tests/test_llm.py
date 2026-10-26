import json

import httpx
import pytest

from app.core.llm import FakeLLM, LLMError, OpenAILLM

KEY = "sk-test-secret-key-123"


def _llm(handler, retries=1):
    return OpenAILLM(KEY, transport=httpx.MockTransport(handler), retries=retries)


def _ok(text="hello"):
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


async def test_fake_is_deterministic():
    assert await FakeLLM().complete("s", "u") == await FakeLLM().complete("x", "y")


async def test_sends_system_and_user_as_separate_messages():
    seen = []

    def handler(req):
        seen.append(req)
        return _ok("  answer  ")

    out = await _llm(handler).complete("RULES", "QUESTION")
    assert out == "answer"
    body = json.loads(seen[0].content)
    assert body["messages"] == [
        {"role": "system", "content": "RULES"},
        {"role": "user", "content": "QUESTION"},
    ]
    assert body["temperature"] == 0 and body["max_tokens"] == 500
    assert seen[0].headers["Authorization"] == f"Bearer {KEY}"


async def test_retries_on_429_then_succeeds():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(429) if len(calls) == 1 else _ok()

    assert await _llm(handler).complete("s", "u") == "hello"
    assert len(calls) == 2


async def test_client_error_is_not_retried():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(400, text="bad")

    with pytest.raises(LLMError):
        await _llm(handler).complete("s", "u")
    assert len(calls) == 1


@pytest.mark.parametrize("resp", [
    httpx.Response(200, json={"choices": []}),
    httpx.Response(200, json={"choices": [{"message": {"content": "   "}}]}),
    httpx.Response(200, text="not json"),
])
async def test_unusable_bodies_raise(resp):
    with pytest.raises(LLMError):
        await _llm(lambda req: resp).complete("s", "u")


async def test_errors_never_contain_key_or_prompt():
    with pytest.raises(LLMError) as exc:
        await _llm(lambda req: httpx.Response(500)).complete("SECRET-SYSTEM", "SECRET-USER")
    msg = str(exc.value)
    assert KEY not in msg and "SECRET" not in msg

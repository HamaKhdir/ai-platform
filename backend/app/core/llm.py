from typing import Protocol

import httpx


class LLMError(Exception):
    """Provider failed or returned something unusable. Never carries prompt text."""


class LLM(Protocol):
    model_name: str

    async def complete(self, system: str, user: str) -> str: ...


class FakeLLM:
    """Deterministic and offline: tests never send text to a provider."""

    model_name = "fake-llm"
    last_usage: tuple[int, int] | None = (0, 0)

    async def complete(self, system: str, user: str) -> str:
        return "FAKE ANSWER"


def _usage(body: object) -> tuple[int, int] | None:
    try:
        u = body["usage"]  # type: ignore[index]
        return int(u["prompt_tokens"]), int(u["completion_tokens"])
    except (KeyError, TypeError, ValueError):
        return None


class OpenAILLM:
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        model: str = "gpt-4.1-mini",
        max_output_tokens: int = 500,
        transport: "httpx.AsyncBaseTransport | None" = None,
        retries: int = 1,
    ):
        self.model_name = model
        self._key = api_key
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._max = max_output_tokens
        self._transport = transport
        self._retries = retries
        self.last_usage: tuple[int, int] | None = None

    async def complete(self, system: str, user: str) -> str:
        body = {
            "model": self.model_name,
            "temperature": 0,
            "max_tokens": self._max,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        headers = {"Authorization": f"Bearer {self._key}"}
        last = "unknown"
        async with httpx.AsyncClient(transport=self._transport, timeout=60.0) as client:
            for _ in range(self._retries + 1):
                try:
                    r = await client.post(self._url, json=body, headers=headers)
                except httpx.HTTPError as exc:
                    last = type(exc).__name__
                    continue
                if r.status_code == 429 or r.status_code >= 500:
                    last = f"http {r.status_code}"
                    continue
                if r.status_code != 200:
                    raise LLMError(f"provider returned http {r.status_code}")
                try:
                    content = r.json()["choices"][0]["message"]["content"]
                except (ValueError, KeyError, IndexError, TypeError):
                    raise LLMError("provider returned an unreadable body") from None
                if not isinstance(content, str) or not content.strip():
                    raise LLMError("provider returned an empty answer")
                self.last_usage = _usage(r.json())
                return content.strip()
        raise LLMError(f"provider unavailable ({last})")

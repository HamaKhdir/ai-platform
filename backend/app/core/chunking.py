import re
from functools import lru_cache

import tiktoken

ENCODING = "cl100k_base"
_SENTENCE = re.compile(r"(?<=[.!?؟۔])\s+")


@lru_cache(maxsize=1)
def _enc() -> tiktoken.Encoding:
    return tiktoken.get_encoding(ENCODING)


def count_tokens(text: str) -> int:
    return len(_enc().encode(text))


def _check(max_tokens: int, overlap: int) -> None:
    if max_tokens <= 0 or overlap < 0 or overlap >= max_tokens:
        raise ValueError("need 0 <= overlap < max_tokens and max_tokens > 0")


def _hard_split(text: str, max_tokens: int) -> list[str]:
    ids = _enc().encode(text)
    return [_enc().decode(ids[i : i + max_tokens]) for i in range(0, len(ids), max_tokens)]


def _units(text: str, max_tokens: int) -> list[str]:
    out: list[str] = []
    for para in (p.strip() for p in text.split("\n\n")):
        if not para:
            continue
        if count_tokens(para) <= max_tokens:
            out.append(para)
            continue
        for sent in (s.strip() for s in _SENTENCE.split(para)):
            if not sent:
                continue
            if count_tokens(sent) <= max_tokens:
                out.append(sent)
            else:
                out.extend(_hard_split(sent, max_tokens))
    return out


def _tail(text: str, overlap: int) -> str:
    if overlap == 0:
        return ""
    ids = _enc().encode(text)
    return _enc().decode(ids[-overlap:])


def split(text: str, max_tokens: int = 500, overlap: int = 75) -> list[str]:
    _check(max_tokens, overlap)
    chunks: list[str] = []
    cur = ""
    for unit in _units(text, max_tokens):
        joined = f"{cur}\n\n{unit}" if cur else unit
        if count_tokens(joined) <= max_tokens:
            cur = joined
            continue
        if cur:
            chunks.append(cur)
        seed = _tail(cur, overlap)
        trial = f"{seed}\n\n{unit}" if seed else unit
        cur = trial if count_tokens(trial) <= max_tokens else unit
    if cur:
        chunks.append(cur)
    return chunks

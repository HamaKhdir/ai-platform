import pytest

from app.core.chunking import count_tokens, split

EN = "The quick brown fox jumps over the lazy dog. "
KU = "ئەمە دەقێکی کوردییە بۆ پشکنین. "


def para(sentence, n):
    return sentence * n


def test_never_exceeds_max_tokens():
    for s in (EN, KU):
        text = "\n\n".join(para(s, 30) for _ in range(5))
        chunks = split(text, 100, 15)
        assert len(chunks) > 1
        assert max(count_tokens(c) for c in chunks) <= 100


def test_short_text_is_one_chunk():
    assert split("hello world", 100, 10) == ["hello world"]


def test_empty_text_gives_no_chunks():
    assert split("", 100, 10) == []
    assert split("   \n\n  ", 100, 10) == []


def test_invalid_params_raise():
    for mt, ov in ((0, 0), (10, 10), (10, 11), (10, -1)):
        with pytest.raises(ValueError):
            split("x", mt, ov)


def test_overlap_repeats_tail():
    text = " ".join(f"Unique sentence number {i} ends here." for i in range(40))
    chunks = split(text, 60, 20)
    assert len(chunks) > 2
    last_sentence = chunks[0].split(".")[-2].strip()
    assert last_sentence in chunks[1]


def test_no_text_lost():
    sentences = [f"Sentence number {i} is here." for i in range(60)]
    chunks = split(" ".join(sentences), 60, 10)
    joined = "\n".join(chunks)
    assert all(s in joined for s in sentences)


def test_oversized_sentence_is_hard_split():
    text = "word" * 400
    chunks = split(text, 50, 5)
    assert len(chunks) > 1
    assert max(count_tokens(c) for c in chunks) <= 50

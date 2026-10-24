import json
import logging
import sys

from app.core.logging import JsonFormatter, request_id_var


def _record(msg="hello %s", args=("x",), exc_info=None, created=0.0):
    r = logging.LogRecord("t", logging.INFO, __file__, 1, msg, args, exc_info)
    r.created = created
    return r


def test_output_is_one_json_object_with_expected_keys():
    out = json.loads(JsonFormatter().format(_record()))
    assert set(out) == {"ts", "level", "logger", "msg", "request_id"}
    assert out["msg"] == "hello x" and out["level"] == "INFO"


def test_timestamp_is_utc():
    out = json.loads(JsonFormatter().format(_record(created=0.0)))
    assert out["ts"] == "1970-01-01T00:00:00Z"


def test_request_id_is_included():
    tok = request_id_var.set("req-123")
    try:
        out = json.loads(JsonFormatter().format(_record()))
    finally:
        request_id_var.reset(tok)
    assert out["request_id"] == "req-123"


def test_exception_goes_into_exc_field():
    try:
        raise ValueError("boom")
    except ValueError:
        rec = _record(exc_info=sys.exc_info())
    out = json.loads(JsonFormatter().format(rec))
    assert "ValueError: boom" in out["exc"]

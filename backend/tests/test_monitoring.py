"""S2: structured logging with request IDs, and optional Sentry."""

import json
import logging
from unittest.mock import patch

from app.core import monitoring
from app.core.monitoring import JsonFormatter, RequestIdFilter, init_sentry, request_id_var


def _record(msg="hello", **extra):
    rec = logging.LogRecord("t", logging.INFO, __file__, 1, msg, None, None)
    for k, v in extra.items():
        setattr(rec, k, v)
    return rec


def test_json_formatter_has_core_fields_and_extras():
    token = request_id_var.set("req-123")
    try:
        rec = _record("GET /x", method="GET", path="/x", status=200, duration_ms=5)
        RequestIdFilter().filter(rec)
        data = json.loads(JsonFormatter().format(rec))
    finally:
        request_id_var.reset(token)
    assert data["message"] == "GET /x"
    assert data["request_id"] == "req-123"
    assert data["level"] == "INFO"
    assert (data["method"], data["path"], data["status"], data["duration_ms"]) == ("GET", "/x", 200, 5)


def test_json_formatter_includes_exception():
    try:
        raise ValueError("boom")
    except ValueError:
        import sys
        rec = logging.LogRecord("t", logging.ERROR, __file__, 1, "failed", None, sys.exc_info())
    assert "ValueError: boom" in json.loads(JsonFormatter().format(rec))["exception"]


def test_setup_logging_is_idempotent_and_switches_format():
    root = logging.getLogger()
    saved, saved_level = list(root.handlers), root.level
    try:
        monitoring.setup_logging("WARNING", json_logs=True)
        monitoring.setup_logging("WARNING", json_logs=True)
        ours = [h for h in root.handlers if getattr(h, "_cognify", False)]
        assert len(ours) == 1 and isinstance(ours[0].formatter, JsonFormatter)
        assert root.level == logging.WARNING
    finally:
        root.handlers = saved
        root.setLevel(saved_level)


def test_sentry_is_off_without_dsn():
    with patch("sentry_sdk.init") as init:
        assert init_sentry(None) is False
        assert init_sentry("") is False
    init.assert_not_called()


def test_sentry_init_never_sends_personal_data():
    with patch("sentry_sdk.init") as init:
        assert init_sentry("https://k@o0.ingest.sentry.io/1", "production", 0.1, "3.0.0") is True
    kwargs = init.call_args.kwargs
    assert kwargs["send_default_pii"] is False
    assert kwargs["max_request_body_size"] == "never"
    assert kwargs["environment"] == "production" and kwargs["traces_sample_rate"] == 0.1


def test_request_is_logged_with_matching_request_id(test_client, caplog):
    with caplog.at_level(logging.INFO, logger="main"):
        res = test_client.get("/health?user_id=secret-user")
    rid = res.headers["X-Request-ID"]
    lines = [r for r in caplog.records if r.name == "main" and getattr(r, "path", None) == "/health"]
    assert lines, "request line not logged"
    assert lines[0].status == 200
    assert "secret-user" not in lines[0].getMessage()
    assert lines[0].request_id == rid

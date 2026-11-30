"""Gradio demo — deploy lên Render.

Render không chạy được Ollama local → trỏ LLM_BASE_URL tới API thật
(xem .env.example và Environment trong Render Dashboard).
"""
import logging
import os
from urllib.parse import urlparse

import gradio as gr

from config import CONFIG
from limits import RATE_LIMITED, DemoLimiter, client_ip
from llm import (
    DAILY_CAP_MSG,
    ERROR_MSG,
    RATE_LIMIT_MSG,
    TOO_LONG_MSG,
    build_messages,
    content_text,
    describe_error,
    stream_chat_plain,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("chatbot")


# Demo public trên Render dùng API trả phí → chặn spam/lạm dụng (xem limits.py)
limiter = DemoLimiter(CONFIG["demo_rate_limit_per_min"], CONFIG["demo_daily_cap"])


def _log_ip_headers(request) -> None:
    """TEMPORARY: log hashed IP-related headers to see what Render forwards."""
    import hashlib
    h = getattr(request, "headers", None) or {}
    def tag(v):
        return ",".join(hashlib.sha256(x.strip().encode()).hexdigest()[:6] for x in v.split(",")) if v else "-"
    host = getattr(getattr(request, "client", None), "host", "") or ""
    log.info("ipdebug xff=%s true-client-ip=%s cf-connecting-ip=%s x-real-ip=%s peer=%s",
                tag(h.get("x-forwarded-for", "")), tag(h.get("true-client-ip", "")),
                tag(h.get("cf-connecting-ip", "")), tag(h.get("x-real-ip", "")), tag(host))


def respond(message, history: list[dict], request: gr.Request = None):
    message = content_text(message).strip()
    if not message:
        return
    if len(message) > CONFIG["max_input_chars"]:
        yield TOO_LONG_MSG.format(limit=CONFIG["max_input_chars"])
        return
    _log_ip_headers(request)
    blocked = limiter.check(client_ip(request))
    if blocked:
        log.warning("request blocked: %s limit", blocked)
        yield (
            RATE_LIMIT_MSG.format(limit=limiter.per_minute)
            if blocked == RATE_LIMITED
            else DAILY_CAP_MSG
        )
        return
    messages = build_messages(CONFIG["system"], history, message)
    partial = ""
    try:
        for token in stream_chat_plain(messages):
            partial += token
            yield partial
    except Exception as exc:  # UI chỉ thấy thông báo chung; chi tiết (không có key) vào log server
        log.error("LLM call failed: %s", describe_error(exc))
        yield (partial + "\n\n" if partial else "") + ERROR_MSG


# Mặc định Gradio chỉ chạy 1 request/lần → 1 câu trả lời chậm làm mọi người phải chờ.
demo = gr.ChatInterface(
    respond,
    title="Chatbot GĐ1",
    description="Chatbot streaming — demo project GĐ1 (AI Engineer Roadmap).",
    concurrency_limit=CONFIG["demo_concurrency"],
)
demo.queue(default_concurrency_limit=CONFIG["demo_concurrency"])

DEFAULT_PORT = 7860


def server_port(value: str | None) -> int:
    """PORT từ env (Render/Koyeb cấp); rỗng/sai → cảnh báo và dùng 7860 thay vì crash."""
    if not value or not value.strip():
        return DEFAULT_PORT
    try:
        port = int(value)
    except ValueError:
        port = 0
    if 1 <= port <= 65535:
        return port
    log.warning("Invalid PORT=%r (expected 1-65535); falling back to %s", value, DEFAULT_PORT)
    return DEFAULT_PORT

if __name__ == "__main__":
    log.info(
        "backend host=%s model=%s max_tokens=%s timeout=%ss reasoning_effort=%s "
        "rate_limit=%s/min daily_cap=%s concurrency=%s",
        urlparse(CONFIG["base_url"]).netloc,
        CONFIG["model"],
        CONFIG["max_tokens"],
        CONFIG["timeout"],
        CONFIG.get("reasoning_effort"),
        CONFIG["demo_rate_limit_per_min"] or "off",
        CONFIG["demo_daily_cap"] or "off",
        CONFIG["demo_concurrency"],
    )
    # Render/Koyeb cấp PORT qua env; local mặc định 7860.
    demo.launch(
        server_name=os.getenv("GRADIO_SERVER_NAME", "127.0.0.1"),
        server_port=server_port(os.getenv("PORT")),
    )

"""Gradio demo — deploy lên Render.

Render không chạy được Ollama local → trỏ LLM_BASE_URL tới API thật
(xem .env.example và Environment trong Render Dashboard).
"""
import logging
import os
from urllib.parse import urlparse

import gradio as gr

from config import CONFIG
from llm import TOO_LONG_MSG, build_messages, content_text, describe_error, stream_chat_plain

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("chatbot")

ERROR_MSG = "Xin lỗi, hiện không kết nối được tới mô hình. Vui lòng thử lại sau."


def respond(message, history: list[dict]):
    message = content_text(message).strip()
    if not message:
        return
    if len(message) > CONFIG["max_input_chars"]:
        yield TOO_LONG_MSG.format(limit=CONFIG["max_input_chars"])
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


demo = gr.ChatInterface(
    respond,
    title="Chatbot GĐ1",
    description="Chatbot streaming — demo project GĐ1 (AI Engineer Roadmap).",
)

if __name__ == "__main__":
    log.info(
        "backend host=%s model=%s max_tokens=%s timeout=%ss reasoning_effort=%s",
        urlparse(CONFIG["base_url"]).netloc,
        CONFIG["model"],
        CONFIG["max_tokens"],
        CONFIG["timeout"],
        CONFIG.get("reasoning_effort"),
    )
    # Render/Koyeb cấp PORT qua env; local mặc định 7860.
    demo.launch(
        server_name=os.getenv("GRADIO_SERVER_NAME", "127.0.0.1"),
        server_port=int(os.getenv("PORT", "7860")),
    )

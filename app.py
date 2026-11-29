"""Gradio demo — deploy lên Render.

Render không chạy được Ollama local → trỏ LLM_BASE_URL tới API thật
(xem .env.example và Environment trong Render Dashboard).
"""
import os

import gradio as gr

from config import CONFIG
from llm import TOO_LONG_MSG, build_messages, content_text, stream_chat_plain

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
    except Exception:  # không lộ chi tiết lỗi/API key ra UI
        yield (partial + "\n\n" if partial else "") + ERROR_MSG


demo = gr.ChatInterface(
    respond,
    title="Chatbot GĐ1",
    description="Chatbot streaming — demo project GĐ1 (AI Engineer Roadmap).",
)

if __name__ == "__main__":
    # Render/Koyeb cấp PORT qua env; local mặc định 7860.
    demo.launch(
        server_name=os.getenv("GRADIO_SERVER_NAME", "127.0.0.1"),
        server_port=int(os.getenv("PORT", "7860")),
    )

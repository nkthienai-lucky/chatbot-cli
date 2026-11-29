"""Gradio demo — deploy lên Render.

Render không chạy được Ollama local → trỏ LLM_BASE_URL tới API thật
(xem .env.example và Environment trong Render Dashboard).
"""
import os

import gradio as gr

from config import CONFIG
from llm import stream_chat_plain


def respond(message: str, history: list[dict]):
    messages = [{"role": "system", "content": CONFIG["system"]}]
    # Gradio 6 có thể kèm key phụ (metadata...) — chỉ gửi role/content cho API.
    messages += [{"role": m["role"], "content": m["content"]} for m in history]
    messages.append({"role": "user", "content": message})
    partial = ""
    for token in stream_chat_plain(messages):
        partial += token
        yield partial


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

"""Entrypoint CLI — chat loop đọc stdin, in streaming, giữ lịch sử hội thoại."""
import argparse
import sys

# Windows console mặc định cp1252 → crash khi in tiếng Việt; chuẩn hoá UTF-8.
for stream in (sys.stdout, sys.stdin):
    try:
        stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

from config import CONFIG
from llm import TOO_LONG_MSG, build_messages, describe_error, stream_chat, trim_history


def chat_loop(system: str, model: str | None = None) -> None:
    history: list[dict] = []  # chỉ user/assistant; system thêm khi gửi
    print(f"[backend: {CONFIG['base_url']} | model: {model or CONFIG['model']}]")
    print("Nhập câu hỏi (exit/quit để thoát).\n")
    while True:
        try:
            question = input("Bạn: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not question:
            continue
        if question.lower() in {"exit", "quit"}:
            break
        if len(question) > CONFIG["max_input_chars"]:
            print(f"[{TOO_LONG_MSG.format(limit=CONFIG['max_input_chars'])}]")
            continue
        messages = build_messages(system, history, question)
        print("Bot: ", end="", flush=True)
        try:
            answer = stream_chat(messages, echo=True, model=model)
        except KeyboardInterrupt:  # Ctrl+C khi đang stream: bỏ lượt, hỏi lại được
            print("\n[Đã dừng]")
            continue
        except Exception as exc:  # API chết / sai key / model không tồn tại
            print(f"\n[Lỗi: {describe_error(exc)}]")  # đã gỡ API key
            continue
        print()
        if not answer.strip():  # model không trả lời → không lưu lượt rỗng vào lịch sử
            continue
        history += [
            {"role": "user", "content": question},
            {"role": "assistant", "content": answer},
        ]
        history = trim_history(history)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Chatbot GĐ1 — CLI streaming, 2 backend.")
    parser.add_argument("--system", default=CONFIG["system"], help='System prompt tùy chỉnh (--system "" = không dùng system prompt)')
    parser.add_argument("--model", default=None, help="Override model (mặc định: LLM_MODEL)")
    args = parser.parse_args()
    chat_loop(args.system, args.model)

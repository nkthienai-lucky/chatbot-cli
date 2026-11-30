"""Wrapper gọi API OpenAI-compatible — dùng chung cho CLI và Gradio."""
from openai import OpenAI

from config import CONFIG

client = OpenAI(
    base_url=CONFIG["base_url"],
    api_key=CONFIG["api_key"],
    timeout=CONFIG["timeout"],
    max_retries=0,  # timeout nghĩa là timeout, không tự thử lại ngầm
)

TOO_LONG_MSG = "Tin nhắn quá dài (tối đa {limit} ký tự). Vui lòng rút gọn rồi gửi lại."


def content_text(content) -> str:
    """Chuẩn hoá content của Gradio (str, list các part, file...) thành chuỗi."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        content = [content]
    if isinstance(content, (list, tuple)):
        texts = []
        for part in content:
            if isinstance(part, str):
                texts.append(part)
            elif isinstance(part, dict) and part.get("type") == "text":
                texts.append(str(part.get("text") or ""))
        return "\n".join(t for t in texts if t)
    return ""


def trim_history(history: list[dict], max_turns: int | None = None) -> list[dict]:
    """Giữ N lượt gần nhất (1 lượt = user + assistant ≈ 2 message)."""
    n = (CONFIG["max_history_turns"] if max_turns is None else max_turns) * 2
    return history[-n:] if n > 0 else []


def build_messages(system: str, history: list[dict], message: str) -> list[dict]:
    """system + lịch sử đã lọc (chỉ user/assistant, content là chuỗi) + câu hỏi mới."""
    limit = CONFIG["max_input_chars"]
    clean = [
        # history do client gửi lên: cắt từng tin để không thể nhét payload khổng lồ
        {"role": m["role"], "content": content_text(m.get("content"))[:limit]}
        for m in history
        if m.get("role") in ("user", "assistant")
    ]
    clean = [m for m in clean if m["content"]]
    return [
        {"role": "system", "content": system},
        *trim_history(clean),
        {"role": "user", "content": message},
    ]


def _create_stream(messages: list[dict], model: str | None = None):
    extra = {}
    if CONFIG.get("reasoning_effort"):
        extra["extra_body"] = {"reasoning_effort": CONFIG["reasoning_effort"]}
    return client.chat.completions.create(
        model=model or CONFIG["model"],
        messages=messages,
        stream=True,
        max_tokens=CONFIG["max_tokens"],
        **extra,
    )


def _delta(chunk) -> str | None:
    """Lấy text của chunk; chunk không có choices (vd. usage) → None."""
    if not chunk.choices:
        return None
    return chunk.choices[0].delta.content


def describe_error(exc: Exception, limit: int = 300) -> str:
    """Mô tả lỗi để ghi log server: loại lỗi + status + đầu thông báo, đã gỡ API key."""
    parts = [type(exc).__name__]
    status = getattr(exc, "status_code", None)
    if status is not None:
        parts.append(f"status={status}")
    text = str(exc).replace("\n", " ")
    key = CONFIG.get("api_key") or ""
    if key and len(key) >= 4:
        text = text.replace(key, "***")
    parts.append(text[:limit])
    return " | ".join(parts)


EMPTY_MSG = (
    "[Model không trả về nội dung — có thể đã dùng hết LLM_MAX_TOKENS cho phần suy luận. "
    "Hãy tăng LLM_MAX_TOKENS rồi thử lại.]"
)


def stream_chat(messages: list[dict], echo: bool = True, model: str | None = None) -> str:
    """Stream câu trả lời. echo=True in từng token ra terminal (CLI); echo=False chỉ thu text.

    Trả về toàn bộ câu trả lời.
    """
    parts: list[str] = []
    for chunk in _create_stream(messages, model):
        delta = _delta(chunk)
        if delta:
            if echo:
                print(delta, end="", flush=True)  # stream mượt = flush từng mảnh
            parts.append(delta)
    text = "".join(parts)
    if not text.strip() and echo:
        print(EMPTY_MSG, end="", flush=True)
    return text


def stream_chat_plain(messages: list[dict], model: str | None = None):
    """Yield từng token — dùng cho UI hiển thị dần (Gradio)."""
    produced = False
    for chunk in _create_stream(messages, model):
        delta = _delta(chunk)
        if delta:
            produced = True
            yield delta
    if not produced:
        yield EMPTY_MSG

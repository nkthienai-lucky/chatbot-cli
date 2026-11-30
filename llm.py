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
ERROR_MSG = "Xin lỗi, hiện không kết nối được tới mô hình. Vui lòng thử lại sau."
EMPTY_MSG = (
    "[Model không trả về nội dung — có thể đã dùng hết LLM_MAX_TOKENS cho phần suy luận. "
    "Hãy tăng LLM_MAX_TOKENS rồi thử lại.]"
)

RATE_LIMIT_MSG = "Bạn gửi hơi nhanh — demo giới hạn {limit} tin nhắn/phút cho mỗi người. Vui lòng chờ một chút rồi thử lại."
DAILY_CAP_MSG = (
    "Demo đã hết lượt dùng miễn phí của hôm nay (giới hạn chung cho mọi người). "
    "Vui lòng quay lại sau 0h UTC (7h sáng giờ Việt Nam), hoặc tự chạy bản CLI theo README."
)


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


def _is_notice(text: str) -> bool:
    """Thông báo do app sinh ra (lỗi, quá dài, rỗng, bị giới hạn lượt) — không phải câu trả lời thật của model."""
    return (
        text.startswith(TOO_LONG_MSG.split("{")[0])
        or text.endswith(ERROR_MSG)
        or text == EMPTY_MSG
        or text.startswith(RATE_LIMIT_MSG.split("{")[0])
        or text == DAILY_CAP_MSG
    )


def _fit_budget(messages: list[dict], budget: int) -> list[dict]:
    """Bỏ tin cũ nhất tới khi tổng độ dài <= budget; lịch sử luôn bắt đầu bằng tin user."""
    total = sum(len(m["content"]) for m in messages)
    start = 0
    while start < len(messages) and (total > budget or messages[start]["role"] != "user"):
        total -= len(messages[start]["content"])
        start += 1
    return messages[start:]


def build_messages(system: str, history: list[dict], message: str) -> list[dict]:
    """system (bỏ qua nếu rỗng) + lịch sử đã lọc (chỉ user/assistant, content là chuỗi) + câu hỏi mới."""
    limits = {"user": CONFIG["max_input_chars"], "assistant": CONFIG["max_assistant_chars"]}
    # history do client gửi lên có thể dài tuỳ ý: chỉ xét phần đuôi đủ cho N lượt (dư chỗ cho
    # các lượt bị lọc vì là thông báo lỗi) thay vì duyệt cả danh sách.
    raw_cap = max(CONFIG["max_history_turns"], 0) * 8
    clean: list[dict] = []
    for m in history[-raw_cap:] if raw_cap else []:
        if not isinstance(m, dict):
            continue
        role = m.get("role")
        if role not in limits:
            continue
        text = content_text(m.get("content"))
        if not text:
            continue
        if role == "assistant" and _is_notice(text):
            # Gradio lưu cả thông báo lỗi vào history → bỏ cả lượt (câu hỏi chưa được trả lời)
            if clean and clean[-1]["role"] == "user":
                clean.pop()
            continue
        # cắt từng tin để không thể nhét payload khổng lồ; câu trả lời được phép dài hơn câu hỏi
        clean.append({"role": role, "content": text[: limits[role]]})
    # system rỗng (vd. `--system ""`) = không gửi system message, thay vì gửi một tin rỗng
    head = [{"role": "system", "content": system}] if system and system.strip() else []
    return [
        *head,
        *_fit_budget(trim_history(clean), CONFIG["max_history_chars"]),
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

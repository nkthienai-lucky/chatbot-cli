"""Module config backend — mọi thứ "đổi được" nằm ở đây.

Đổi backend = đổi env var LLM_BASE_URL (hoặc file .env), không sửa code logic.
Giá trị env rỗng được coi như chưa đặt → dùng mặc định.
"""
import logging
import os

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


def _int(key: str, default: int, minimum: int = 1) -> int:
    """Đọc số nguyên từ env; sai/rỗng/nhỏ hơn minimum → dùng mặc định."""
    try:
        value = int(os.getenv(key) or default)
    except ValueError:
        return default
    return value if value >= minimum else default


log = logging.getLogger("chatbot.config")

REASONING_EFFORTS = ("none", "minimal", "low", "medium", "high")


def _reasoning_effort(base_url: str) -> str | None:
    """Model suy luận (qwen3.5...) đốt hết max_tokens cho phần "nghĩ". Ollama local: tắt mặc định;
    backend khác: chỉ gửi khi đặt LLM_REASONING_EFFORT (none/minimal/low/medium/high).
    "default" = không gửi; giá trị khác → cảnh báo và bỏ qua (dùng hành vi mặc định)."""
    local_default = "none" if ":11434" in base_url else None
    value = (os.getenv("LLM_REASONING_EFFORT") or "").strip().lower()
    if not value:
        return local_default
    if value == "default":
        return None
    if value not in REASONING_EFFORTS:
        log.warning(
            "Ignoring invalid LLM_REASONING_EFFORT=%r (allowed: %s, default)",
            value,
            ", ".join(REASONING_EFFORTS),
        )
        return local_default
    return value


CONFIG = {
    "base_url": os.getenv("LLM_BASE_URL") or "http://localhost:11434/v1",
    "api_key": os.getenv("LLM_API_KEY") or "ollama",
    "model": os.getenv("LLM_MODEL") or "qwen3.5:9b",
    "system": os.getenv("LLM_SYSTEM") or "Bạn là trợ lý hữu ích, trả lời bằng tiếng Việt.",
    "max_tokens": _int("LLM_MAX_TOKENS", 4096),  # giới hạn độ dài câu trả lời
    "timeout": _int("LLM_TIMEOUT", 120),  # giây
    "max_input_chars": _int("LLM_MAX_INPUT_CHARS", 4000),  # tin user (mới và trong lịch sử)
    "max_assistant_chars": _int("LLM_MAX_ASSISTANT_CHARS", 16000),  # mỗi câu trả lời trong lịch sử
    "max_history_chars": _int("LLM_MAX_HISTORY_CHARS", 64000),  # tổng lịch sử gửi kèm
    "max_history_turns": _int("LLM_MAX_HISTORY_TURNS", 20),
    # Chỉ áp dụng cho demo web (app.py); 0 = tắt
    "demo_rate_limit_per_min": _int("DEMO_RATE_LIMIT_PER_MIN", 10, minimum=0),  # mỗi IP
    "demo_daily_cap": _int("DEMO_DAILY_CAP", 500, minimum=0),  # toàn server, reset 0h UTC
    "demo_concurrency": _int("DEMO_CONCURRENCY", 4),  # số request xử lý song song
}
CONFIG["reasoning_effort"] = _reasoning_effort(CONFIG["base_url"])

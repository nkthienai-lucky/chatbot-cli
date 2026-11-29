"""Module config backend — mọi thứ "đổi được" nằm ở đây.

Đổi backend = đổi env var LLM_BASE_URL (hoặc file .env), không sửa code logic.
Giá trị env rỗng được coi như chưa đặt → dùng mặc định.
"""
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


CONFIG = {
    "base_url": os.getenv("LLM_BASE_URL") or "http://localhost:11434/v1",
    "api_key": os.getenv("LLM_API_KEY") or "ollama",
    "model": os.getenv("LLM_MODEL") or "qwen3.5:9b",
    "system": os.getenv("LLM_SYSTEM") or "Bạn là trợ lý hữu ích, trả lời bằng tiếng Việt.",
    "max_tokens": _int("LLM_MAX_TOKENS", 1024),  # giới hạn độ dài câu trả lời
    "timeout": _int("LLM_TIMEOUT", 120),  # giây
    "max_input_chars": _int("LLM_MAX_INPUT_CHARS", 4000),
    "max_history_turns": _int("LLM_MAX_HISTORY_TURNS", 20),
}

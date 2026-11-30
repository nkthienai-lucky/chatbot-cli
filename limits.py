"""Chống lạm dụng cho demo public: giới hạn tốc độ theo IP + trần request mỗi ngày.

Lưu trong bộ nhớ của process (Render free chạy 1 instance; restart = reset) — đủ cho demo,
không cần Redis. Thread-safe vì Gradio xử lý nhiều request song song.
"""
import threading
import time
from collections import deque
from datetime import datetime, timezone

RATE_LIMITED = "rate"
DAILY_CAPPED = "daily"


def _utc_day(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).date().isoformat()


class DemoLimiter:
    """per_minute: số request tối đa mỗi client trong 60s trượt; daily_cap: tổng request
    mỗi ngày UTC của cả server. 0 = tắt giới hạn tương ứng."""

    WINDOW = 60.0
    PRUNE_EVERY = 1024  # dọn client hết hạn khi số key vượt mức này

    def __init__(self, per_minute: int, daily_cap: int, clock=time.time):
        self.per_minute = per_minute
        self.daily_cap = daily_cap
        self._clock = clock
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}
        self._day = ""
        self._day_count = 0

    def check(self, client: str) -> str | None:
        """Ghi nhận 1 request nếu được phép → None; bị chặn → RATE_LIMITED / DAILY_CAPPED
        (request bị chặn không bị tính)."""
        now = self._clock()
        with self._lock:
            hits = None
            if self.per_minute:
                hits = self._hits.setdefault(client, deque())
                while hits and hits[0] <= now - self.WINDOW:
                    hits.popleft()
                if len(hits) >= self.per_minute:
                    return RATE_LIMITED
            if self.daily_cap:
                day = _utc_day(now)
                if day != self._day:
                    self._day, self._day_count = day, 0
                if self._day_count >= self.daily_cap:
                    if hits is not None and not hits:
                        del self._hits[client]
                    return DAILY_CAPPED
                self._day_count += 1
            if hits is not None:
                hits.append(now)
                if len(self._hits) > self.PRUNE_EVERY:
                    self._prune(now)
        return None

    def _prune(self, now: float) -> None:
        cutoff = now - self.WINDOW
        for key in [k for k, q in self._hits.items() if not q or q[-1] <= cutoff]:
            del self._hits[key]


def client_ip(request) -> str:
    """IP client từ gr.Request.

    Render đứng sau Cloudflare: Cloudflare ghi đè ``CF-Connecting-IP`` /
    ``True-Client-IP`` bằng IP thật, còn hop đầu của ``X-Forwarded-For`` do
    client tự gửi nên giả mạo được. Vì vậy ưu tiên hai header của Cloudflare,
    chỉ dùng ``X-Forwarded-For`` khi không có chúng (chạy local / proxy khác).
    """
    if request is None:
        return "unknown"
    headers = getattr(request, "headers", None) or {}

    def header(name: str) -> str:
        return (headers.get(name) or headers.get(name.title()) or "").strip()

    for name in ("cf-connecting-ip", "true-client-ip"):
        value = header(name)
        if value:
            return value
    first = header("x-forwarded-for").split(",")[0].strip()
    if first:
        return first
    client = getattr(request, "client", None)
    return getattr(client, "host", None) or "unknown"

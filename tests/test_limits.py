import threading
from datetime import datetime, timezone
from types import SimpleNamespace as NS

import pytest

import llm
from limits import DAILY_CAPPED, RATE_LIMITED, DemoLimiter, client_ip


class Clock:
    def __init__(self, t=1_700_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


def test_sliding_window_per_client():
    clock = Clock()
    lim = DemoLimiter(per_minute=2, daily_cap=0, clock=clock)
    assert lim.check("a") is None
    clock.t += 30
    assert lim.check("a") is None
    assert lim.check("a") == RATE_LIMITED
    assert lim.check("b") is None  # other client unaffected
    clock.t += 30.5  # first hit has left the 60s window
    assert lim.check("a") is None
    assert lim.check("a") == RATE_LIMITED


def test_blocked_requests_are_not_counted():
    clock = Clock()
    lim = DemoLimiter(per_minute=1, daily_cap=0, clock=clock)
    assert lim.check("a") is None
    for _ in range(5):
        clock.t += 10
        assert lim.check("a") == RATE_LIMITED
    clock.t += 15  # 65s after the only counted hit
    assert lim.check("a") is None


def test_daily_cap_is_global_and_resets_at_utc_midnight():
    midnight = datetime(2026, 11, 30, tzinfo=timezone.utc).timestamp()
    clock = Clock(midnight - 10)
    lim = DemoLimiter(per_minute=0, daily_cap=2, clock=clock)
    assert lim.check("a") is None
    assert lim.check("b") is None
    assert lim.check("c") == DAILY_CAPPED
    clock.t = midnight + 1
    assert lim.check("c") is None


def test_rate_limited_request_does_not_use_daily_quota():
    clock = Clock()
    lim = DemoLimiter(per_minute=1, daily_cap=2, clock=clock)
    assert lim.check("a") is None
    assert lim.check("a") == RATE_LIMITED
    assert lim.check("b") is None
    assert lim.check("c") == DAILY_CAPPED


def test_zero_disables_limits():
    lim = DemoLimiter(per_minute=0, daily_cap=0)
    assert all(lim.check("a") is None for _ in range(1000))


def test_stale_clients_are_pruned():
    clock = Clock()
    lim = DemoLimiter(per_minute=5, daily_cap=0, clock=clock)
    for i in range(lim.PRUNE_EVERY):
        lim.check(f"ip{i}")
    clock.t += 61
    lim.check("new")
    assert set(lim._hits) == {"new"}


def test_limiter_is_thread_safe():
    lim = DemoLimiter(per_minute=0, daily_cap=100)
    results = []

    def worker():
        for _ in range(50):
            results.append(lim.check("x"))

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count(None) == 100
    assert results.count(DAILY_CAPPED) == 300


def test_client_ip_prefers_first_forwarded_hop():
    req = NS(headers={"x-forwarded-for": "203.0.113.5, 10.0.0.1"}, client=NS(host="10.0.0.2"))
    assert client_ip(req) == "203.0.113.5"
    assert client_ip(NS(headers={}, client=NS(host="10.0.0.2"))) == "10.0.0.2"
    assert client_ip(NS(headers={"x-forwarded-for": " "}, client=None)) == "unknown"
    assert client_ip(None) == "unknown"


def _fake_stream(calls):
    def fake(messages, model=None):
        calls.append(messages)
        yield "ok"

    return fake


def test_respond_rate_limits_per_ip(monkeypatch):
    import app

    calls = []
    monkeypatch.setattr(app, "stream_chat_plain", _fake_stream(calls))
    monkeypatch.setattr(app, "limiter", DemoLimiter(per_minute=1, daily_cap=0))
    req_a = NS(headers={"x-forwarded-for": "1.1.1.1"}, client=NS(host="proxy"))
    req_b = NS(headers={"x-forwarded-for": "2.2.2.2"}, client=NS(host="proxy"))
    assert list(app.respond("hi", [], req_a)) == ["ok"]
    out = list(app.respond("hi again", [], req_a))
    assert out == [llm.RATE_LIMIT_MSG.format(limit=1)]
    assert list(app.respond("hi", [], req_b)) == ["ok"]
    assert len(calls) == 2


def test_respond_daily_cap(monkeypatch):
    import app

    calls = []
    monkeypatch.setattr(app, "stream_chat_plain", _fake_stream(calls))
    monkeypatch.setattr(app, "limiter", DemoLimiter(per_minute=0, daily_cap=1))
    assert list(app.respond("hi", [])) == ["ok"]
    assert list(app.respond("hi", [])) == [llm.DAILY_CAP_MSG]
    assert len(calls) == 1


def test_empty_or_too_long_messages_do_not_consume_quota(monkeypatch):
    import app

    monkeypatch.setattr(app, "stream_chat_plain", _fake_stream([]))
    monkeypatch.setattr(app, "limiter", DemoLimiter(per_minute=1, daily_cap=0))
    list(app.respond("  ", []))
    list(app.respond("x" * (app.CONFIG["max_input_chars"] + 1), []))
    assert list(app.respond("hi", [])) == ["ok"]


@pytest.mark.parametrize("notice", [llm.RATE_LIMIT_MSG.format(limit=10), llm.DAILY_CAP_MSG])
def test_limit_notices_are_not_sent_back_as_history(notice):
    history = [
        {"role": "user", "content": "q-ok"},
        {"role": "assistant", "content": "a-ok"},
        {"role": "user", "content": "q-limited"},
        {"role": "assistant", "content": notice},
    ]
    out = llm.build_messages("sys", history, "new")
    assert [m["content"] for m in out] == ["sys", "q-ok", "a-ok", "new"]


def test_client_ip_prefers_cloudflare_header_over_spoofable_forwarded_for():
    # Seen live on Render: a client-supplied X-Forwarded-For becomes the first
    # hop, while Cloudflare's headers carry the real client IP.
    headers = {
        "x-forwarded-for": "203.0.113.9, 198.51.100.7, 10.0.0.1",
        "cf-connecting-ip": "198.51.100.7",
        "true-client-ip": "198.51.100.7",
    }
    assert client_ip(NS(headers=headers, client=NS(host="203.0.113.9"))) == "198.51.100.7"
    only_true = {"x-forwarded-for": "203.0.113.9", "true-client-ip": "198.51.100.8"}
    assert client_ip(NS(headers=only_true, client=None)) == "198.51.100.8"

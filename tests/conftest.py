import pytest


@pytest.fixture(autouse=True)
def _no_demo_limits(monkeypatch):
    """Tests call app.respond many times; disable the demo rate limit unless a test sets one."""
    import app
    from limits import DemoLimiter

    monkeypatch.setattr(app, "limiter", DemoLimiter(0, 0))

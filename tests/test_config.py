import importlib.util
from pathlib import Path


def _load():
    spec = importlib.util.spec_from_file_location("config_fresh", Path(__file__).parent.parent / "config.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.CONFIG


def test_empty_env_falls_back_to_defaults(monkeypatch):
    for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL", "LLM_SYSTEM", "LLM_MAX_TOKENS"):
        monkeypatch.setenv(k, "")
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)
    cfg = _load()
    assert cfg["base_url"] == "http://localhost:11434/v1"
    assert cfg["api_key"] == "ollama"
    assert cfg["model"] == "qwen3.5:9b"
    assert "tiếng Việt" in cfg["system"]
    assert cfg["max_tokens"] == 4096


def test_invalid_int_env_uses_default(monkeypatch):
    monkeypatch.setenv("LLM_MAX_TOKENS", "abc")
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: None)
    assert _load()["max_tokens"] == 4096


def test_nonpositive_numbers_fall_back_to_defaults(monkeypatch):
    import importlib

    import config

    monkeypatch.setenv("LLM_TIMEOUT", "0")
    monkeypatch.setenv("LLM_MAX_TOKENS", "-5")
    monkeypatch.setenv("LLM_MAX_HISTORY_TURNS", "0")
    cfg = importlib.reload(config).CONFIG
    assert cfg["timeout"] == 120 and cfg["max_tokens"] == 4096 and cfg["max_history_turns"] == 20
    monkeypatch.undo()
    importlib.reload(config)


def test_reasoning_effort_defaults(monkeypatch):
    import config

    monkeypatch.delenv("LLM_REASONING_EFFORT", raising=False)
    assert config._reasoning_effort("http://localhost:11434/v1") == "none"
    assert config._reasoning_effort("https://api.example.com/v1") is None
    monkeypatch.setenv("LLM_REASONING_EFFORT", "low")
    assert config._reasoning_effort("https://api.example.com/v1") == "low"
    monkeypatch.setenv("LLM_REASONING_EFFORT", "default")
    assert config._reasoning_effort("http://localhost:11434/v1") is None


def test_invalid_reasoning_effort_is_ignored_with_warning(monkeypatch, caplog):
    import config

    monkeypatch.setenv("LLM_REASONING_EFFORT", "turbo")
    with caplog.at_level("WARNING", logger="chatbot.config"):
        assert config._reasoning_effort("https://api.example.com/v1") is None
        assert config._reasoning_effort("http://localhost:11434/v1") == "none"
    assert "turbo" in caplog.text and "LLM_REASONING_EFFORT" in caplog.text


def test_reasoning_effort_is_case_insensitive(monkeypatch):
    import config

    monkeypatch.setenv("LLM_REASONING_EFFORT", " High ")
    assert config._reasoning_effort("https://api.example.com/v1") == "high"

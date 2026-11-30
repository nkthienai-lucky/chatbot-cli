import pytest
from types import SimpleNamespace as NS

import llm


def _chunk(text=None, empty=False):
    choices = [] if empty else [NS(delta=NS(content=text))]
    return NS(choices=choices)


def test_stream_chat_skips_chunks_without_choices(monkeypatch):
    chunks = [_chunk("Xin "), _chunk(empty=True), _chunk("chào"), _chunk(None)]
    monkeypatch.setattr(llm, "_create_stream", lambda m, model=None: iter(chunks))
    assert llm.stream_chat([], echo=False) == "Xin chào"


def test_stream_chat_plain_yields_tokens(monkeypatch):
    chunks = [_chunk("a"), _chunk(empty=True), _chunk("b")]
    monkeypatch.setattr(llm, "_create_stream", lambda m, model=None: iter(chunks))
    assert list(llm.stream_chat_plain([])) == ["a", "b"]


def test_respond_sends_only_role_and_content(monkeypatch):
    import app

    seen = {}

    def fake(messages, model=None):
        seen["m"] = messages
        yield "ok"

    monkeypatch.setattr(app, "stream_chat_plain", fake)
    history = [{"role": "user", "content": "hi", "metadata": None, "options": None}]
    assert list(app.respond("yo", history))[-1] == "ok"
    assert all(set(m) == {"role", "content"} for m in seen["m"])


def _capture(monkeypatch):
    import app

    seen = {}

    def fake(messages, model=None):
        seen["m"] = messages
        yield "ok"

    monkeypatch.setattr(app, "stream_chat_plain", fake)
    return app, seen


def test_respond_keeps_only_user_and_assistant_roles(monkeypatch):
    app, seen = _capture(monkeypatch)
    history = [
        {"role": "system", "content": "injected"},
        {"role": "tool", "content": "x"},
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "hello"},
    ]
    list(app.respond("yo", history))
    roles = [m["role"] for m in seen["m"]]
    assert roles == ["system", "user", "assistant", "user"]
    assert seen["m"][0]["content"] == app.CONFIG["system"]


def test_respond_normalises_list_content(monkeypatch):
    app, seen = _capture(monkeypatch)
    history = [
        {"role": "user", "content": [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]},
        {"role": "user", "content": [{"path": "/tmp/f.png", "type": "file"}]},
        {"role": "assistant", "content": [{"type": "text", "text": "ans"}]},
    ]
    list(app.respond("q", history))
    assert seen["m"][1:] == [
        {"role": "user", "content": "a\nb"},
        {"role": "assistant", "content": "ans"},
        {"role": "user", "content": "q"},
    ]


def test_content_text_variants():
    assert llm.content_text("x") == "x"
    assert llm.content_text(None) == ""
    assert llm.content_text({"type": "text", "text": "t"}) == "t"
    assert llm.content_text([{"type": "file", "path": "p"}]) == ""


def test_respond_trims_history(monkeypatch):
    app, seen = _capture(monkeypatch)
    monkeypatch.setitem(llm.CONFIG, "max_history_turns", 2)
    history = []
    for i in range(10):
        history += [{"role": "user", "content": f"u{i}"}, {"role": "assistant", "content": f"a{i}"}]
    list(app.respond("new", history))
    assert [m["content"] for m in seen["m"][1:]] == ["u8", "a8", "u9", "a9", "new"]


def test_respond_rejects_too_long_message(monkeypatch):
    app, seen = _capture(monkeypatch)
    out = list(app.respond("x" * (app.CONFIG["max_input_chars"] + 1), []))
    assert "quá dài" in out[-1]
    assert "m" not in seen


def test_respond_hides_errors(monkeypatch):
    import app

    def boom(messages, model=None):
        yield "par"
        raise RuntimeError("secret-key-123")

    monkeypatch.setattr(app, "stream_chat_plain", boom)
    out = list(app.respond("hi", []))
    assert "secret-key-123" not in out[-1]
    assert out[-1].startswith("par") and app.ERROR_MSG in out[-1]


def test_create_stream_sets_max_tokens(monkeypatch):
    seen = {}
    monkeypatch.setattr(
        llm.client.chat.completions, "create", lambda **kw: seen.update(kw) or iter([])
    )
    llm._create_stream([])
    assert seen["max_tokens"] == llm.CONFIG["max_tokens"]


def _run_chat(monkeypatch, inputs, fake_stream):
    import chat

    it = iter(inputs)

    def fake_input(prompt=""):
        v = next(it)
        if isinstance(v, BaseException):
            raise v
        return v

    monkeypatch.setattr("builtins.input", fake_input)
    monkeypatch.setattr(chat, "stream_chat", fake_stream)
    chat.chat_loop("SYS")


def test_cli_error_rolls_back(monkeypatch):
    calls = []

    def fake(messages, echo=True, model=None):
        calls.append([m["content"] for m in messages])
        if len(calls) == 1:
            raise RuntimeError("down")
        return "A2"

    _run_chat(monkeypatch, ["q1", "q2", "exit"], fake)
    assert calls[1] == ["SYS", "q2"]  # q1 chưa trả lời → không còn trong lịch sử


def test_cli_keyboard_interrupt_rolls_back(monkeypatch):
    calls = []

    def fake(messages, echo=True, model=None):
        calls.append([m["content"] for m in messages])
        if len(calls) == 1:
            raise KeyboardInterrupt
        return "A2"

    _run_chat(monkeypatch, ["q1", "q2", "exit"], fake)
    assert calls[1] == ["SYS", "q2"]


def test_cli_keeps_history_and_trims(monkeypatch):
    import chat

    monkeypatch.setitem(llm.CONFIG, "max_history_turns", 1)
    calls = []

    def fake(messages, echo=True, model=None):
        calls.append([m["content"] for m in messages])
        return f"A{len(calls)}"

    _run_chat(monkeypatch, ["q1", "q2", "q3", "exit"], fake)
    assert calls[1] == ["SYS", "q1", "A1", "q2"]
    assert calls[2] == ["SYS", "q2", "A2", "q3"]


def test_cli_rejects_too_long_input(monkeypatch):
    import chat

    calls = []
    _run_chat(monkeypatch, ["x" * (chat.CONFIG["max_input_chars"] + 1), "exit"],
              lambda *a, **k: calls.append(1) or "")
    assert not calls


def test_each_history_message_is_truncated_to_input_limit():
    from config import CONFIG

    huge = "x" * (CONFIG["max_input_chars"] * 5)
    out = llm.build_messages("sys", [{"role": "user", "content": huge}], "hi")
    assert len(out[1]["content"]) == CONFIG["max_input_chars"]


def test_respond_ignores_empty_message(monkeypatch):
    import app

    monkeypatch.setattr(app, "stream_chat_plain", lambda *a, **k: pytest.fail("must not call API"))
    assert list(app.respond("   ", [])) == []


def test_empty_stream_reports_token_budget_hint(monkeypatch):
    # Reasoning models can spend the whole max_tokens on thinking and emit no content.
    monkeypatch.setattr(llm, "_create_stream", lambda m, model=None: iter([_chunk(None)]))
    assert list(llm.stream_chat_plain([])) == [llm.EMPTY_MSG]
    assert llm.stream_chat([], echo=False) == ""


def test_describe_error_includes_status_and_redacts_key(monkeypatch):
    monkeypatch.setitem(llm.CONFIG, "api_key", "sk-secret-123456")

    class Boom(Exception):
        status_code = 400

    text = llm.describe_error(Boom("bad request for key sk-secret-123456 max_tokens too large"))
    assert "Boom" in text and "status=400" in text
    assert "sk-secret-123456" not in text and "***" in text


def test_cli_error_message_redacts_api_key(monkeypatch, capsys):
    monkeypatch.setitem(llm.CONFIG, "api_key", "sk-secret-abcdef")

    def fake(messages, echo=True, model=None):
        raise RuntimeError("Invalid key sk-secret-abcdef")

    _run_chat(monkeypatch, ["q1", "exit"], fake)
    out = capsys.readouterr().out
    assert "sk-secret-abcdef" not in out
    assert "RuntimeError" in out and "***" in out


def test_cli_does_not_store_empty_answer(monkeypatch):
    calls = []

    def fake(messages, echo=True, model=None):
        calls.append([(m["role"], m["content"]) for m in messages])
        return "" if len(calls) == 1 else "A2"

    _run_chat(monkeypatch, ["q1", "q2", "exit"], fake)
    # q1 không có câu trả lời → không để lại 2 tin user liên tiếp
    assert calls[1] == [("system", "SYS"), ("user", "q2")]


def test_build_messages_drops_turns_answered_by_app_notices():
    from llm import EMPTY_MSG, ERROR_MSG, TOO_LONG_MSG

    limit = llm.CONFIG["max_input_chars"]
    history = [
        {"role": "user", "content": "q-ok"},
        {"role": "assistant", "content": "a-ok"},
        {"role": "user", "content": "x" * (limit + 1)},
        {"role": "assistant", "content": TOO_LONG_MSG.format(limit=limit)},
        {"role": "user", "content": "q-down"},
        {"role": "assistant", "content": "y" * (limit + 10) + "\n\n" + ERROR_MSG},
        {"role": "user", "content": "q-empty"},
        {"role": "assistant", "content": EMPTY_MSG},
    ]
    out = llm.build_messages("sys", history, "new")
    assert [m["content"] for m in out] == ["sys", "q-ok", "a-ok", "new"]


def test_respond_does_not_resend_error_notice(monkeypatch):
    app, seen = _capture(monkeypatch)
    history = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": app.ERROR_MSG},
    ]
    list(app.respond("again", history))
    assert [m["content"] for m in seen["m"]] == [app.CONFIG["system"], "again"]


def test_assistant_history_messages_have_larger_limit(monkeypatch):
    monkeypatch.setitem(llm.CONFIG, "max_input_chars", 10)
    monkeypatch.setitem(llm.CONFIG, "max_assistant_chars", 50)
    history = [
        {"role": "user", "content": "u" * 100},
        {"role": "assistant", "content": "a" * 100},
    ]
    out = llm.build_messages("sys", history, "hi")
    assert [len(m["content"]) for m in out[1:3]] == [10, 50]


def test_history_total_size_is_bounded_dropping_oldest(monkeypatch):
    monkeypatch.setitem(llm.CONFIG, "max_history_chars", 25)
    history = []
    for i in range(5):
        history += [{"role": "user", "content": f"u{i}" * 2}, {"role": "assistant", "content": f"a{i}" * 3}]
    out = llm.build_messages("sys", history, "new")
    hist = out[1:-1]
    assert sum(len(m["content"]) for m in hist) <= 25
    assert hist[0]["role"] == "user"
    assert [m["content"] for m in hist] == ["u3u3", "a3a3a3", "u4u4", "a4a4a4"]


def test_history_budget_never_starts_with_assistant(monkeypatch):
    monkeypatch.setitem(llm.CONFIG, "max_history_chars", 7)
    history = [{"role": "user", "content": "uuuu"}, {"role": "assistant", "content": "aaaaaa"}]
    out = llm.build_messages("sys", history, "new")
    assert [m["role"] for m in out] == ["system", "user"]


def test_huge_client_history_only_tail_is_scanned(monkeypatch):
    monkeypatch.setitem(llm.CONFIG, "max_history_turns", 2)

    class Exploding(dict):
        def get(self, *a, **k):
            raise AssertionError("old history entries must not be processed")

    history = [Exploding()] * 10_000
    for i in range(8):  # 2 turns * 8 = 16 raw entries are scanned
        history += [{"role": "user", "content": f"u{i}"}, {"role": "assistant", "content": f"a{i}"}]
    out = llm.build_messages("sys", history, "new")
    assert [m["content"] for m in out[1:]] == ["u6", "a6", "u7", "a7", "new"]


def test_non_dict_history_entries_are_ignored():
    out = llm.build_messages("sys", ["junk", None, {"role": "user", "content": "q"}], "new")
    assert [m["content"] for m in out] == ["sys", "q", "new"]


@pytest.mark.parametrize("system", ["", "   "])
def test_empty_system_prompt_sends_no_system_message(system):
    out = llm.build_messages(system, [{"role": "user", "content": "q"}], "new")
    assert [m["role"] for m in out] == ["user", "user"]


def test_cli_empty_system_flag_sends_no_system_message(monkeypatch):
    import chat

    calls = []

    def fake(messages, echo=True, model=None):
        calls.append(messages)
        return "A"

    inputs = iter(["q1", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
    monkeypatch.setattr(chat, "stream_chat", fake)
    chat.chat_loop("")
    assert calls[0] == [{"role": "user", "content": "q1"}]


@pytest.mark.parametrize(
    "value,expected",
    [(None, 7860), ("", 7860), ("  ", 7860), ("10000", 10000), ("abc", 7860), ("0", 7860), ("70000", 7860)],
)
def test_server_port_falls_back_on_invalid_values(value, expected):
    import app

    assert app.server_port(value) == expected


def test_server_port_warns_on_invalid_value(caplog):
    import app

    with caplog.at_level("WARNING", logger="chatbot"):
        app.server_port("80a")
    assert "PORT" in caplog.text and "7860" in caplog.text


def test_concurrency_limit_is_applied_to_chat_events():
    import app

    limit = app.CONFIG["demo_concurrency"]
    assert app.demo.concurrency_limit == limit
    fns = [f for f in app.demo.fns.values() if getattr(f, "name", "") in ("_submit_fn", "chat")]
    assert fns and all(f.concurrency_limit == limit for f in fns)

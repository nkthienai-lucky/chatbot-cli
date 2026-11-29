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

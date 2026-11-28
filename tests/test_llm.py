import json

import pytest

from app.core import config, llm


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "LITIGATION_DATA_DIR", tmp_path)
    return tmp_path


def test_chain_prefers_groq_and_ends_with_ollama(env):
    (env / "llm_keys.json").write_text(json.dumps(
        {"groq": "gsk-a", "mistral": "m-b"}))
    chain = llm.provider_chain()
    assert [c[0] for c in chain] == ["groq", "mistral", "ollama"]


def test_save_and_load_key(env):
    llm.save_key("groq", "  gsk-new  ")
    assert llm.load_keys()["groq"] == "gsk-new"


class FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self._payload).encode()


def test_chat_uses_groq_when_available(env, monkeypatch):
    (env / "llm_keys.json").write_text(json.dumps({"groq": "gsk-a"}))
    monkeypatch.setattr(llm.urllib.request, "urlopen",
                        lambda req, timeout: FakeResp(
                            {"choices": [{"message": {"content": "ok"}}]}))
    out = llm.chat([{"role": "user", "content": "ping"}])
    assert out == {"text": "ok", "provider": "groq"}


def test_chat_falls_back_when_groq_fails(env, monkeypatch):
    (env / "llm_keys.json").write_text(json.dumps({"groq": "gsk-a", "mistral": "m-b"}))

    def fake_urlopen(req, timeout):
        if "groq" in req.full_url:
            raise RuntimeError("groq down")
        return FakeResp({"choices": [{"message": {"content": "mistral ok"}}]})

    monkeypatch.setattr(llm.urllib.request, "urlopen", fake_urlopen)
    out = llm.chat([{"role": "user", "content": "ping"}])
    assert out == {"text": "mistral ok", "provider": "mistral"}

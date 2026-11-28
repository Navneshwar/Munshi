"""The optional LLM parser: Groq (free tier) or OpenAI, chosen by which key is set. No real calls."""
import json

from app import parser_llm

ANSWER = {"intent": "ask_stock", "item": "anchor bolt", "size": "10 mm", "qty": None,
          "from": None, "to": None, "customer": None, "supplier": None}


class FakeResponse:
    def raise_for_status(self):
        pass

    def json(self):
        return {"choices": [{"message": {"content": json.dumps(ANSWER)}}]}


def capture(monkeypatch):
    sent = {}

    def fake_post(url, headers, json, timeout):
        sent.update(url=url, key=headers["Authorization"], model=json["model"])
        return FakeResponse()

    monkeypatch.setattr(parser_llm.httpx, "post", fake_post)
    return sent


def test_groq_key_uses_groq(monkeypatch):
    sent = capture(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test-not-real")
    assert parser_llm.parse("bolt nilamai sollu", False, [], [])["intent"] == "ask_stock"
    assert sent["url"].startswith("https://api.groq.com/") and sent["key"] == "Bearer gsk-test-not-real"


def test_groq_wins_when_both_keys_are_set(monkeypatch):
    sent = capture(monkeypatch)
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test-not-real")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-real")
    monkeypatch.setenv("GROQ_MODEL", "some-groq-model")
    parser_llm.parse("bolt nilamai sollu", False, [], [])
    assert sent["url"].startswith("https://api.groq.com/") and sent["model"] == "some-groq-model"


def test_openai_key_alone_still_works(monkeypatch):
    sent = capture(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-real")
    parser_llm.parse("bolt nilamai sollu", False, [], [])
    assert sent["url"].startswith("https://api.openai.com/")


def test_no_key_means_no_call(monkeypatch):
    sent = capture(monkeypatch)
    assert parser_llm.parse("bolt nilamai sollu", False, [], []) is None and sent == {}


# ---------- local model (docker compose --profile local-ai) ----------

class FakeTags:
    def __init__(self, names):
        self.names = names

    def raise_for_status(self):
        pass

    def json(self):
        return {"models": [{"name": n} for n in self.names]}


def local(monkeypatch, names):
    probes = []

    def fake_get(url, timeout):
        probes.append(url)
        return FakeTags(names)

    monkeypatch.setenv("OLLAMA_URL", "http://ollama:11434")
    monkeypatch.setattr(parser_llm.httpx, "get", fake_get)
    parser_llm._local.clear()
    return probes


def test_local_model_is_used_once_downloaded(monkeypatch):
    local(monkeypatch, ["qwen2.5:1.5b"])
    sent = capture(monkeypatch)
    assert parser_llm.parse("bolt nilamai sollu", False, [], [])["intent"] == "ask_stock"
    assert sent["url"] == "http://ollama:11434/v1/chat/completions" and sent["model"] == "qwen2.5:1.5b"


def test_local_model_still_downloading_means_rules_only(monkeypatch):
    local(monkeypatch, [])
    sent = capture(monkeypatch)
    assert parser_llm.provider() is None and parser_llm.parse("x y", False, [], []) is None and sent == {}


def test_cloud_key_wins_over_local_model(monkeypatch):
    local(monkeypatch, ["qwen2.5:1.5b"])
    monkeypatch.setenv("GROQ_API_KEY", "gsk-test-not-real")
    assert parser_llm.provider()[1].startswith("https://api.groq.com/")


def test_local_check_is_cached(monkeypatch):
    probes = local(monkeypatch, ["qwen2.5:1.5b"])
    for _ in range(5):
        parser_llm.provider()
    assert len(probes) == 1

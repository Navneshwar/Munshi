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

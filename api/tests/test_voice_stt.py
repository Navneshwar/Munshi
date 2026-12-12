"""ASR-provider contract tests; no audio leaves the test process."""
import asyncio

from starlette.requests import Request

from app import main


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def raise_for_status(self):
        pass

    def json(self):
        return self.body


class FakeClient:
    last = None

    def __init__(self, timeout):
        self.timeout = timeout

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        pass

    async def post(self, url, **kwargs):
        FakeClient.last = {"url": url, **kwargs}
        return FakeResponse({"transcript": "Anchor bolt"} if "sarvam" in url else {"text": "Anchor bolt"})


def test_health_reports_only_selected_server_stt_readiness(monkeypatch):
    monkeypatch.setenv("VOICE_STT_PROVIDER", "sarvam")
    monkeypatch.setenv("SARVAM_API_KEY", "sarvam-test-not-real")
    monkeypatch.setenv("GROQ_API_KEY", "groq-test-not-real")

    keys = main._keys()

    assert keys["voice_stt_provider"] == "sarvam"
    assert keys["voice_stt_ready"] is True


def request_with_audio():
    async def receive():
        return {"type": "http.request", "body": b"sample-audio", "more_body": False}

    return Request({"type": "http", "method": "POST", "path": "/api/stt",
                    "query_string": b"", "headers": [(b"content-type", b"audio/webm;codecs=opus")]}, receive)


def test_sarvam_is_default_asr(monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "sarvam-test-not-real")
    monkeypatch.setenv("GROQ_API_KEY", "groq-test-not-real")
    monkeypatch.delenv("VOICE_STT_PROVIDER", raising=False)
    monkeypatch.setattr(main.httpx, "AsyncClient", FakeClient)

    result = asyncio.run(main.stt(request_with_audio()))

    assert result == {"text": "Anchor bolt"}
    assert FakeClient.last["url"] == "https://api.sarvam.ai/speech-to-text"
    assert FakeClient.last["headers"] == {
        "api-subscription-key": "sarvam-test-not-real"
    }
    assert FakeClient.last["data"] == {
        "model": "saaras:v4",
        "mode": "codemix",
    }
    assert FakeClient.last["files"]["file"][0:1] == ("voice.webm",)


def test_elevenlabs_can_be_selected_as_alternative(monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "eleven-test-not-real")
    monkeypatch.setenv("VOICE_STT_PROVIDER", "elevenlabs")
    monkeypatch.setattr(main.httpx, "AsyncClient", FakeClient)

    result = asyncio.run(main.stt(request_with_audio()))

    assert result == {"text": "Anchor bolt"}
    assert FakeClient.last["url"] == "https://api.elevenlabs.io/v1/speech-to-text"
    assert FakeClient.last["headers"] == {"xi-api-key": "eleven-test-not-real"}
    assert FakeClient.last["data"]["model_id"] == "scribe_v3"
    assert FakeClient.last["files"]["file"][0:1] == ("voice.webm",)


def test_sarvam_is_opt_in_and_uses_codemix(monkeypatch):
    monkeypatch.setenv("VOICE_STT_PROVIDER", "sarvam")
    monkeypatch.setenv("SARVAM_API_KEY", "sarvam-test-not-real")
    monkeypatch.setattr(main.httpx, "AsyncClient", FakeClient)

    result = asyncio.run(main.stt(request_with_audio()))

    assert result == {"text": "Anchor bolt"}
    assert FakeClient.last["url"] == "https://api.sarvam.ai/speech-to-text"
    assert FakeClient.last["headers"] == {"api-subscription-key": "sarvam-test-not-real"}
    assert FakeClient.last["data"] == {"model": "saaras:v4", "mode": "codemix"}


def test_missing_asr_key_returns_clear_configuration_error(monkeypatch):
    monkeypatch.setenv("VOICE_STT_PROVIDER", "groq")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    result = asyncio.run(main.stt(request_with_audio()))

    assert result.status_code == 501
    assert "type instead" in result.body.decode().lower()


def test_groq_lets_whisper_detect_the_language_for_tanglish(monkeypatch):
    monkeypatch.setenv("VOICE_STT_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "groq-test-not-real")
    monkeypatch.setattr(main.httpx, "AsyncClient", FakeClient)

    result = asyncio.run(main.stt(request_with_audio()))

    assert result == {"text": "Anchor bolt"}
    assert "language" not in FakeClient.last["data"]


def test_tts_without_a_key_tells_the_app_to_use_the_browser_voice(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    result = asyncio.run(main.tts(main.TtsIn(text="Vanakkam")))
    assert result.status_code == 501


def test_tts_sends_tamil_to_sarvam_and_returns_mp3(monkeypatch):
    import base64

    class TtsClient(FakeClient):
        async def post(self, url, **kwargs):
            FakeClient.last = {"url": url, **kwargs}
            return FakeResponse({"audios": [base64.b64encode(b"mp3-bytes").decode()]})

    monkeypatch.setenv("SARVAM_API_KEY", "sarvam-test-not-real")
    monkeypatch.setattr(main.httpx, "AsyncClient", TtsClient)
    result = asyncio.run(main.tts(main.TtsIn(text="வணக்கம்", language="ta-IN")))
    assert result.body == b"mp3-bytes" and result.media_type == "audio/mpeg"
    assert FakeClient.last["url"] == "https://api.sarvam.ai/text-to-speech"
    assert FakeClient.last["json"]["language_code"] == "ta-IN" and FakeClient.last["json"]["model"] == "bulbul:v3"


def test_sarvam_gets_the_shop_vocabulary_as_keyterms(monkeypatch):
    import json
    monkeypatch.setenv("VOICE_STT_PROVIDER", "sarvam")
    monkeypatch.setenv("SARVAM_API_KEY", "sarvam-test-not-real")
    monkeypatch.setattr(main.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(main, "stt_vocabulary", lambda db: ["Fan Belt A42", "Murugan"])
    asyncio.run(main.stt(request_with_audio()))
    assert json.loads(FakeClient.last["data"]["keyterms"]) == ["Fan Belt A42", "Murugan"]


def test_groq_gets_the_shop_vocabulary_as_prompt(monkeypatch):
    monkeypatch.setenv("VOICE_STT_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "groq-test-not-real")
    monkeypatch.setattr(main.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(main, "stt_vocabulary", lambda db: ["Fan Belt A42", "Murugan"])
    asyncio.run(main.stt(request_with_audio()))
    assert FakeClient.last["data"]["prompt"] == "Fan Belt A42, Murugan"


def test_no_vocabulary_means_no_keyterms(monkeypatch):
    monkeypatch.setenv("VOICE_STT_PROVIDER", "sarvam")
    monkeypatch.setenv("SARVAM_API_KEY", "sarvam-test-not-real")
    monkeypatch.setattr(main.httpx, "AsyncClient", FakeClient)
    asyncio.run(main.stt(request_with_audio()))
    assert "keyterms" not in FakeClient.last["data"]


def test_the_counter_parser_uses_a_small_model_by_default(monkeypatch):
    from app import parser_llm
    monkeypatch.setenv("GROQ_API_KEY", "groq-test-not-real")
    monkeypatch.delenv("GROQ_PARSER_MODEL", raising=False)
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    assert parser_llm.provider()[2] == "openai/gpt-oss-20b"

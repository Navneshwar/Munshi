import os
import tempfile

# Must be set before app.db is imported.
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
for key in ("OPENAI_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY", "ELEVENLABS_API_KEY",
            "SARVAM_API_KEY", "KRISP_API_KEY", "GOOGLE_TTS_API_KEY"):
    os.environ.pop(key, None)
os.environ.pop("OLLAMA_URL", None)
os.environ.pop("GOOGLE_TTS_API_KEY", None)

import pytest  # noqa: E402

from app import actions, sample_data  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402


@pytest.fixture
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    actions._question.clear()  # Munshi's open question must not leak between tests
    session = SessionLocal()
    # Keep operation-focused tests free of the four demo requests; the sample-loader tests exercise
    # the full jury dataset, including requests, in a separate isolated database.
    sample_data.load(session, include_requests=False)
    yield session
    session.close()

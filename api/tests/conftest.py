import os
import tempfile

# Must be set before app.db is imported.
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ.pop("OPENAI_API_KEY", None)
os.environ.pop("GOOGLE_TTS_API_KEY", None)

import pytest  # noqa: E402

from app import sample_data  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402


@pytest.fixture
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    session = SessionLocal()
    sample_data.load(session)
    yield session
    session.close()

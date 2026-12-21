import os
import tempfile

os.environ["CHROMA_DIR"] = tempfile.mkdtemp(prefix="chroma_test_")
os.environ["EMBEDDING_BACKEND"] = "hash"
os.environ["MONGODB_URI"] = ""
os.environ["GROQ_API_KEY"] = ""
os.environ["APP_ENV"] = "test"
os.environ["CORS_ORIGINS"] = "http://127.0.0.1:5500,http://localhost:5500"

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c

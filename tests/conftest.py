import os

# Must be set before the app is imported (settings are read at import time).
# The tests DROP and TRUNCATE tables, so they only ever run against a database named "*test".
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/probashi_test"
)
if not TEST_DATABASE_URL.rsplit("/", 1)[-1].split("?")[0].endswith("test"):
    raise RuntimeError("Refusing to run tests: TEST_DATABASE_URL must point at a database whose name ends in 'test'.")
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-that-is-at-least-32-characters-long")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key-not-used")
os.environ.setdefault("LLM_API_KEY", "test-key-not-used")

import hashlib  # noqa: E402
from datetime import date, timedelta  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.integrations.embeddings import get_embedding_client  # noqa: E402
from app.integrations.llm import LLMResponse, get_llm_client  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.auth.models import Role  # noqa: E402
from app.modules.auth.repositories import UserRepository  # noqa: E402
from app.modules.documents.models import DocStatus, DocType  # noqa: E402
from app.modules.knowledge.models import KnowledgeChunk  # noqa: E402

# The knowledge table needs the pgvector extension, which the plain test Postgres lacks.
# Vector search is exercised in Docker (pgvector image); everything else is tested here.
TEST_TABLES = [t for t in Base.metadata.sorted_tables if t.name != KnowledgeChunk.__tablename__]


class FakeEmbeddings:
    """Deterministic stand-in for the embedding service."""

    async def embed_passages(self, texts):
        return [self._vec(t) for t in texts]

    async def embed_query(self, text):
        return self._vec(text)

    @staticmethod
    def _vec(text):
        digest = hashlib.sha256(text.encode()).digest()
        return [b / 255 for b in digest[:8]]


class ScriptedLLM:
    """Returns pre-scripted responses and records what it was sent."""

    def __init__(self, responses: list[LLMResponse]):
        self.responses = list(responses)
        self.calls: list[dict] = []

    async def complete(self, *, system, messages, tools=None):
        self.calls.append({"system": system, "messages": list(messages), "tools": tools})
        return self.responses.pop(0)


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _schema():
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: Base.metadata.drop_all(c, tables=TEST_TABLES))
        await conn.run_sync(lambda c: Base.metadata.create_all(c, tables=TEST_TABLES))
    yield
    async with engine.begin() as conn:
        await conn.run_sync(lambda c: Base.metadata.drop_all(c, tables=TEST_TABLES))
    await engine.dispose()


@pytest_asyncio.fixture(autouse=True)
async def _clean_tables():
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE users, workers, worker_documents RESTART IDENTITY CASCADE"))
    yield
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def client():
    app.dependency_overrides[get_embedding_client] = lambda: FakeEmbeddings()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def _make_user(email: str, role: Role, password: str = "password123") -> None:
    async with SessionLocal() as session:
        repo = UserRepository(session)
        await repo.create(email=email, full_name=email.split("@")[0].title(), hashed_password=hash_password(password), role=role)
        await repo.commit()


async def _login(client: httpx.AsyncClient, email: str, password: str = "password123") -> dict:
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest_asyncio.fixture
async def admin_headers(client):
    await _make_user("admin@example.com", Role.ADMIN)
    return await _login(client, "admin@example.com")


@pytest_asyncio.fixture
async def staff_headers(client):
    await _make_user("staff@example.com", Role.STAFF)
    return await _login(client, "staff@example.com")


def worker_payload(**overrides) -> dict:
    payload = {
        "full_name": "Rahim Uddin",
        "passport_no": "A01234567",
        "phone": "+8801711000001",
        "district": "Cumilla",
        "destination_country": "Saudi Arabia",
        "job_title": "Electrician",
    }
    payload.update(overrides)
    return payload


@pytest_asyncio.fixture
async def make_worker(client, admin_headers):
    async def _make(**overrides) -> dict:
        response = await client.post("/api/v1/workers", json=worker_payload(**overrides), headers=admin_headers)
        assert response.status_code == 201, response.text
        return response.json()

    return _make


@pytest_asyncio.fixture
async def set_document(client, admin_headers):
    """Set a worker's document status / expiry (days from today)."""

    async def _set(worker_id: int, doc_type: DocType, *, status=DocStatus.VERIFIED, days: int | None = None):
        docs = (await client.get(f"/api/v1/workers/{worker_id}/documents", headers=admin_headers)).json()
        doc = next(d for d in docs if d["doc_type"] == doc_type.value)
        body = {"status": status.value}
        if days is not None:
            body["expiry_date"] = (date.today() + timedelta(days=days)).isoformat()
        response = await client.patch(f"/api/v1/documents/{doc['id']}", json=body, headers=admin_headers)
        assert response.status_code == 200, response.text
        return response.json()

    return _set


@pytest.fixture
def use_llm():
    def _use(responses: list[LLMResponse]) -> ScriptedLLM:
        llm = ScriptedLLM(responses)
        app.dependency_overrides[get_llm_client] = lambda: llm
        return llm

    return _use

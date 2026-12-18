import os

os.environ.setdefault(
    "MEDIGUIDE_DATABASE_URL",
    "postgresql+psycopg://mediguide:mediguide@localhost:5432/mediguide_test",
)
os.environ.setdefault("MEDIGUIDE_JWT_SECRET", "test-secret-not-for-production-use-0123456789")

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from alembic import command
from app.core.db import SessionLocal, engine
from app.core.security import hash_password
from app.main import app
from app.models import AppUser, Base
from app.models.enums import Role

BACKEND_DIR = os.path.dirname(os.path.dirname(__file__))


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    """Run the real migrations (down then up) so tests also cover migration 0001."""
    cfg = Config(os.path.join(BACKEND_DIR, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND_DIR, "alembic"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean_tables():
    yield
    names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def db():
    session = SessionLocal()
    yield session
    session.close()


def make_user(email: str, role: Role, password: str = "correct-horse-battery") -> AppUser:
    with SessionLocal() as s:
        user = AppUser(email=email, password_hash=hash_password(password), role=role)
        s.add(user)
        s.commit()
        return user


def login(client: TestClient, email: str, password: str = "correct-horse-battery") -> dict:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# --- Agent pipeline helpers (step 3) -----------------------------------------------------
@pytest.fixture
def catalogue():
    """Published starter catalogue plus the approved monitored sources."""
    from app.seed import load as seed
    from app.seed import sources as seed_sources

    with SessionLocal() as s:
        seed.run(s, publish=True)
        seed_sources.run(s, approve=True)


@pytest.fixture
def run_daily(catalogue):
    """Run the pipeline offline: fixture sources and the deterministic fake LLM."""
    from app.agents.fake import FakeLLM
    from app.models.enums import RunKind
    from app.pipeline.fetchers import make_http_client
    from app.pipeline.fixtures import RecordingTransport
    from app.pipeline.runner import run_pipeline

    def _run(kind=RunKind.daily, llm=None, transport=None, **kw):
        transport = transport or RecordingTransport()
        with make_http_client(transport()) as http:
            return run_pipeline(kind, llm=llm or FakeLLM(), http=http, triggered_by="test", **kw)

    return _run

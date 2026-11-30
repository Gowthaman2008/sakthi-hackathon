"""Pytest fixtures with isolated temporary SQLite database."""
import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.db import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def test_db(tmp_path):
    db_file = tmp_path / "test_zerodefect.db"
    url = f"sqlite:///{db_file.as_posix()}"
    eng = create_engine(url, connect_args={"check_same_thread": False}, future=True)

    @event.listens_for(eng, "connect")
    def _pragma(conn, _):
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=eng)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    db = TestingSession()
    yield db
    db.close()
    app.dependency_overrides.clear()
    eng.dispose()


@pytest.fixture()
def client(test_db):
    return TestClient(app)

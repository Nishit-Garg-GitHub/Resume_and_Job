import os
import sys
import tempfile
from datetime import date
from pathlib import Path

import pytest

# isolated database for the API tests; must be set before app modules import settings
_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["LLM_PROVIDER"] = "offline"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.orm import sessionmaker  # noqa: E402

from app import db  # noqa: E402
from app.config import settings  # noqa: E402
from app.llm.offline import OfflineReader  # noqa: E402
from app.pipeline import run  # noqa: E402
from app.pipeline.sources import snapshot  # noqa: E402
from app.services import profile  # noqa: E402

SNAPSHOT_DAY = date(2026, 12, 6)


@pytest.fixture
def session():
    eng = db.make_engine("sqlite:///:memory:")
    db.init_db(eng)
    s = sessionmaker(bind=eng, expire_on_commit=False)()
    yield s
    s.close()


@pytest.fixture
def loaded(session):
    """Snapshot ingested + demo user with the sample resume."""
    r = OfflineReader()
    run.run(session, snapshot(settings.snapshot_path), r)
    profile.ingest_resume(session, "demo", settings.sample_resume_path.read_text(encoding="utf-8"), r)
    return session


@pytest.fixture
def jobs_by_company(loaded):
    from sqlalchemy import select

    from app.models import CanonicalJob

    return {j.company: j for j in loaded.scalars(select(CanonicalJob))}

import os
import tempfile
from pathlib import Path

WORKSPACE = Path(tempfile.mkdtemp(prefix="spool-phase-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{WORKSPACE}/test.db"
os.environ["REDIS_URL"] = "redis://127.0.0.1:6390/0"
os.environ["JWT_SECRET"] = "test-secret-with-at-least-32-characters"
os.environ["JWT_ISSUER"] = "spool-phase-test"
os.environ["ARTIFACTS_DIR"] = str(WORKSPACE / "artifacts")

import pytest  # noqa: E402

from migrations.bootstrap import migrate  # noqa: E402
from src.config.settings import ARTIFACTS, Session, engine  # noqa: E402
from src.models.audit import Event  # noqa: E402
from src.models.dataset import Dataset  # noqa: E402
from src.models.release import Release  # noqa: E402
from src.models.review import Review  # noqa: E402
from src.models.run import Run  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db():
    migrate(engine)
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    with Session.begin() as db:
        for model in (Event, Review, Release, Run, Dataset):
            db.query(model).delete()
    yield

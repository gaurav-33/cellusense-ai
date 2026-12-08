import os
import time

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db.models import Base
from app.main import create_app


@pytest.fixture()
def client(tmp_path):
    # Set CELLUSENSE_TEST_DB_URL=postgresql://user@host:port/db to run the API suite against PostgreSQL.
    url = os.environ.get("CELLUSENSE_TEST_DB_URL") or f"sqlite:///{tmp_path / 'test.db'}"
    settings = Settings(database_url=url, model_dir=tmp_path / "models",
                        training_n_jobs=1, enable_external_lookup=False)
    app = create_app(settings)
    if not url.startswith("sqlite"):
        Base.metadata.drop_all(app.state.engine)  # clean slate for every test
    with TestClient(app) as c:
        yield c


def wait_for_job(client, job_id, timeout=240):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = client.get(f"/api/models/jobs/{job_id}").json()
        if j["status"] != "running":
            return j
        time.sleep(0.5)
    raise TimeoutError("training job did not finish")

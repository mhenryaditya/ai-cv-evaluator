import sys, os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.tasks import celery

# Optional: Run Celery tasks synchronously for testing
celery.conf.update(task_always_eager=True)

client = TestClient(app)

@pytest.fixture(scope="session", autouse=True)
def setup_env():
    os.environ["GOOGLE_API_KEY"] = "fake-key-for-tests"
    os.environ["GENAI_LLM_MODEL"] = "gemini-2.5-flash"
    yield

def test_root_route():
    response = client.get("/")
    assert response.status_code in (200, 404)

def test_evaluate_job_enqueue(monkeypatch):
    monkeypatch.setattr("app.tasks.evaluate_job.delay", lambda job_id: {"task_id": "mock123"})

    fake_payload = {
        "job_title": "Backend Engineer",
        "cv_id": "cv123",
        "project_id": "proj123"
    }

    response = client.post("/evaluate", json=fake_payload)
    assert response.status_code in (200, 202)

def test_invalid_payload():
    response = client.post("/evaluate", json={"invalid": "data"})
    assert response.status_code == 422
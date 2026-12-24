"""
Checkpoint 3: FastAPI integration tests covering backend/sentinel/app.py,
dependencies.py, and all REST endpoints under /api/v1 using an isolated
temporary SQLite database (zero mutation to production sentinel.db).
"""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from sentinel.api.routes import projects as projects_routes
from sentinel.app import app
from sentinel.database.database import Base, get_db


@pytest.fixture()
def api_client(tmp_path):
    """Build an isolated FastAPI TestClient backed by tmp_path SQLite DB."""
    db_file = tmp_path / "api_routes_test.db"
    test_engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}")
    TestSession = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with TestSession() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()

    @asynccontextmanager
    async def test_lifespan(_app):
        async with test_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        yield
        await test_engine.dispose()

    orig_lifespan = app.router.lifespan_context
    app.router.lifespan_context = test_lifespan
    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        app.router.lifespan_context = orig_lifespan


# =============================================================================
# CHECKPOINT 3.1: Root, Auth, Keys, Connected APIs, Models, Predict, Monitor
# =============================================================================


def test_routes_auth_keys_apis_models_predict_monitor(api_client):
    # CHECKPOINT 3.1a: Root health endpoint
    root = api_client.get("/")
    assert root.status_code == 200
    assert root.json()["status"] == "healthy"

    # CHECKPOINT 3.1b: Auth register -> duplicate check -> login -> /me
    reg = api_client.post("/api/v1/auth/register", json={"email": "qa@sentinel.dev", "password": "pw"})
    assert reg.status_code == 201
    dup = api_client.post("/api/v1/auth/register", json={"email": "qa@sentinel.dev", "password": "pw"})
    assert dup.status_code == 400

    bad_login = api_client.post("/api/v1/auth/login", json={"email": "qa@sentinel.dev", "password": "wrong"})
    assert bad_login.status_code == 401

    login = api_client.post("/api/v1/auth/login", json={"email": "qa@sentinel.dev", "password": "pw"})
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = api_client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200 and me.json()["email"] == "qa@sentinel.dev"

    # CHECKPOINT 3.1c: SDK API Key lifecycle & auth rejection without key
    assert api_client.post("/api/v1/predict", json={"model_id": "m", "input": {}, "output": {}}).status_code == 401
    gen = api_client.post("/api/v1/keys/generate", json={"name": "CI Key"}, headers=headers)
    assert gen.status_code == 201
    raw_key = gen.json()["raw_key"]
    key_id = gen.json()["id"]
    assert len(api_client.get("/api/v1/keys/", headers=headers).json()) == 1

    # CHECKPOINT 3.1d: Connected APIs & auto-created Model endpoints
    add_api = api_client.post(
        "/api/v1/apis/add",
        json={"name": "Local Llama", "provider": "ollama", "model_name": "llama3.2:1b"},
        headers=headers,
    )
    assert add_api.status_code == 201
    api_id = add_api.json()["id"]
    assert len(api_client.get("/api/v1/apis/", headers=headers).json()) == 1

    with patch("sentinel.api.routes.apis.ollama_client.check_health_and_status", AsyncMock(return_value={"status": "Healthy"})):
        st = api_client.get(f"/api/v1/apis/{api_id}/status", headers=headers)
        assert st.status_code == 200

    models = api_client.get("/api/v1/models/", headers=headers).json()
    assert len(models) == 1
    model_id = models[0]["id"]
    assert api_client.get(f"/api/v1/models/{model_id}", headers=headers).status_code == 200
    assert api_client.get("/api/v1/models/missing-id", headers=headers).status_code == 404

    # CHECKPOINT 3.1e: Prediction ingestion (/predict, /predict/batch, /predict/label) & /monitor
    sdk_headers = {"Authorization": f"Bearer {raw_key}"}
    pred = api_client.post(
        "/api/v1/predict",
        json={"model_id": model_id, "input": {"q": "hi"}, "output": {"a": "ok"}},
        headers=sdk_headers,
    )
    assert pred.status_code == 201
    pred_id = pred.json()["id"]

    batch = api_client.post(
        "/api/v1/predict/batch",
        json={"predictions": [{"model_id": model_id, "input": {"q": "1"}, "output": {"a": "2"}}]},
        headers=sdk_headers,
    )
    assert batch.status_code == 201 and batch.json()["count"] == 1
    lbl = api_client.post("/api/v1/predict/label", json={"prediction_id": pred_id, "actual": {"a": "ok"}}, headers=sdk_headers)
    assert lbl.status_code == 200

    assert api_client.get(f"/api/v1/monitor/{model_id}/health", headers=headers).status_code == 200
    assert api_client.get(f"/api/v1/monitor/{model_id}/drift", headers=headers).status_code == 200
    assert len(api_client.get(f"/api/v1/monitor/{model_id}/features", headers=headers).json()) >= 1

    # CHECKPOINT 3.1f: Key delete & API delete cleanup
    assert api_client.delete(f"/api/v1/keys/{key_id}", headers=headers).status_code == 204
    assert api_client.delete(f"/api/v1/apis/{api_id}", headers=headers).status_code == 204


# =============================================================================
# CHECKPOINT 3.2: Dashboard, Health, Alerts, Projects & Multi-Chat Workspace
# =============================================================================


def test_routes_dashboard_health_alerts_and_projects(api_client):
    # Setup user + connected API
    api_client.post("/api/v1/auth/register", json={"email": "ws@sentinel.dev", "password": "pw"})
    tok = api_client.post("/api/v1/auth/login", json={"email": "ws@sentinel.dev", "password": "pw"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {tok}"}
    api_id = api_client.post(
        "/api/v1/apis/add", json={"name": "WS Model", "provider": "ollama", "model_name": "llama3.2:1b"}, headers=headers
    ).json()["id"]

    # CHECKPOINT 3.2a: Global, Model Dashboard & System metrics
    assert api_client.get("/api/v1/dashboard/global", headers=headers).status_code == 200
    assert api_client.get(f"/api/v1/dashboard/model/{api_id}", headers=headers).json()["id"] == api_id
    assert "display" in api_client.get("/api/v1/dashboard/system-metrics").json()

    # CHECKPOINT 3.2b: Health probes & Alerts routes
    assert api_client.get("/api/v1/health").status_code == 200
    assert api_client.get("/api/v1/health/database").status_code == 200
    assert api_client.get("/api/v1/health/redis").status_code == 200
    with patch("sentinel.api.routes.health.httpx.AsyncClient", side_effect=ConnectionError("off")):
        assert api_client.get("/api/v1/health/all").status_code == 200
    assert isinstance(api_client.get("/api/v1/alerts").json(), list)
    assert api_client.post("/api/v1/alerts/nonexistent/acknowledge").status_code == 404

    # CHECKPOINT 3.2c: Projects CRUD, Chat creation, message sending & deletion
    proj = api_client.post(
        "/api/v1/projects/",
        json={"name": "RAG Support", "system_instructions": "Be factual.", "context_docs": "Refunds take 30 days."},
        headers=headers,
    )
    assert proj.status_code == 201
    proj_id = proj.json()["project"]["id"]
    assert len(api_client.get("/api/v1/projects/", headers=headers).json()["projects"]) == 1
    assert api_client.get(f"/api/v1/projects/{proj_id}", headers=headers).status_code == 200
    assert api_client.put(f"/api/v1/projects/{proj_id}", json={"name": "RAG V2"}, headers=headers).status_code == 200

    chat = api_client.post(f"/api/v1/projects/{proj_id}/chats", json={"title": "Policy"}, headers=headers)
    assert chat.status_code == 201
    chat_id = chat.json()["chat"]["id"]
    assert len(api_client.get(f"/api/v1/projects/{proj_id}/chats", headers=headers).json()["chats"]) == 1
    assert api_client.get(f"/api/v1/projects/{proj_id}/chats/{chat_id}", headers=headers).status_code == 200

    msg = api_client.post(
        f"/api/v1/projects/{proj_id}/chats/{chat_id}/messages",
        json={"content": "Refund window?", "connected_api_id": api_id},
        headers=headers,
    )
    assert msg.status_code == 200

    assert api_client.delete(f"/api/v1/projects/{proj_id}/chats/{chat_id}", headers=headers).status_code == 200
    assert api_client.delete(f"/api/v1/projects/{proj_id}", headers=headers).status_code == 200


# =============================================================================
# CHECKPOINT 3.3: Evals, Failures, Diagnosis, Healing, Requests, Experiments, Prompts, Embeddings, Research
# =============================================================================


def test_routes_eval_diagnosis_healing_requests_prompts_embeddings_research(api_client):
    api_client.post("/api/v1/auth/register", json={"email": "ops@sentinel.dev", "password": "pw"})
    tok = api_client.post("/api/v1/auth/login", json={"email": "ops@sentinel.dev", "password": "pw"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {tok}"}
    api_id = api_client.post(
        "/api/v1/apis/add", json={"name": "Ops Model", "provider": "ollama", "model_name": "llama3.2:1b"}, headers=headers
    ).json()["id"]
    model_id = api_client.get("/api/v1/models/", headers=headers).json()[0]["id"]

    # CHECKPOINT 3.3a: Evaluations (suites, cases, run-quick, single evaluate, jobs)
    suite_res = api_client.post(
        "/api/v1/evaluations/suites", json={"connected_api_id": api_id, "name": "Reg Suite"}, headers=headers
    )
    assert suite_res.status_code == 200
    suite_id = suite_res.json()["id"]
    assert api_client.post(
        f"/api/v1/evaluations/suites/{suite_id}/cases",
        json={"input_text": "SLA?", "expected_output": "4 hours"},
        headers=headers,
    ).status_code == 200
    assert len(api_client.get(f"/api/v1/evaluations/suites/{suite_id[:0]}{api_id}", headers=headers).json()) == 1

    ev = api_client.post(
        "/api/v1/evaluations/evaluate",
        json={"input_text": "Q", "output_text": "A", "expected_output": "A", "context": "A"},
        headers=headers,
    )
    assert ev.status_code == 200 and "overall_score" in ev.json()
    quick = api_client.post("/api/v1/evaluations/run-quick", json={"connected_api_id": api_id}, headers=headers)
    assert quick.status_code == 200 and quick.json()["passed"] >= 1
    assert len(api_client.get(f"/api/v1/evaluations/runs/{api_id}", headers=headers).json()) >= 1
    assert api_client.get("/api/v1/evaluations/jobs/missing-job").status_code == 404

    # CHECKPOINT 3.3b: Failures, Diagnosis, Healing & Heal
    rec = api_client.post(
        "/api/v1/failures/record",
        json={"connected_api_id": api_id, "input_text": "Q", "output_text": "Bad", "failure_type": "FAITHFULNESS"},
        headers=headers,
    )
    assert rec.status_code == 200
    fail_id = rec.json()["id"]
    assert len(api_client.get(f"/api/v1/failures/{api_id}", headers=headers).json()) >= 1
    assert api_client.get(f"/api/v1/failures/details/{fail_id}", headers=headers).status_code == 200
    assert api_client.post(f"/api/v1/failures/{fail_id}/resolve", headers=headers).status_code == 200

    diag = api_client.post(
        "/api/v1/diagnosis/analyze",
        json={"connected_api_id": api_id, "input_text": "Q", "output_text": "Bad", "context": "Facts"},
        headers=headers,
    )
    assert diag.status_code == 200 and "root_cause" in diag.json()

    mut = api_client.post("/api/v1/healing/mutate", json={"prompt": "Answer.", "failure_type": "FAITHFULNESS"}, headers=headers)
    assert mut.status_code == 200 and "healed_prompt" in mut.json()

    with patch("sentinel.api.routes.healing.prompt_healer.generate_healed_prompt", AsyncMock(return_value="Grounded prompt.")):
        trig = api_client.post(
            "/api/v1/healing/trigger",
            json={"connected_api_id": api_id, "original_prompt": "Be helpful", "failing_input": "Q", "failing_output": "Bad"},
            headers=headers,
        )
        assert trig.status_code == 200
    assert len(api_client.get(f"/api/v1/healing/{api_id}", headers=headers).json()) >= 1
    assert api_client.post("/api/v1/healing/h1/promote", json={}, headers=headers).status_code == 200

    trig_m = api_client.post(
        f"/api/v1/heal/{model_id}/trigger",
        json={"model_id": model_id, "force_fix_type": "Concept Drift"},
        headers=headers,
    )
    assert trig_m.status_code == 201
    assert len(api_client.get(f"/api/v1/heal/{model_id}/history", headers=headers).json()) == 1

    # CHECKPOINT 3.3c: Requests ingestion pipeline & telemetry logs
    with patch("sentinel.api.routes.requests.ollama_client.generate_response", AsyncMock(return_value="99.9% uptime")), patch(
        "sentinel.api.routes.requests.prompt_healer.generate_healed_prompt", AsyncMock(return_value="Strict prompt")
    ):
        ing = api_client.post(
            "/api/v1/requests/ingest",
            json={"connected_api_id": api_id, "prompt": "SLA?", "expected_output": "99.9% uptime", "context": "99.9% uptime"},
            headers=headers,
        )
        assert ing.status_code == 200
    logs = api_client.get(f"/api/v1/requests/{api_id}/logs", headers=headers)
    assert logs.status_code == 200 and len(logs.json()) >= 1

    # CHECKPOINT 3.3d: Prompts versioning, Experiments list/run, Embeddings, Benchmarks, Research
    p1 = api_client.post("/api/v1/prompts/", json={"connected_api_id": api_id, "content": "Prompt v1"}, headers=headers).json()
    p2 = api_client.post("/api/v1/prompts/", json={"connected_api_id": api_id, "content": "Prompt v2"}, headers=headers).json()
    assert len(api_client.get(f"/api/v1/prompts/{api_id}", headers=headers).json()) == 2
    assert "score_diff" in api_client.get(f"/api/v1/prompts/compare/{p1['id']}/{p2['id']}", headers=headers).json()

    assert len(api_client.get(f"/api/v1/experiments/{api_id}", headers=headers).json()) >= 1
    exp_run = api_client.post(
        "/api/v1/experiments/run",
        json={"connected_api_id": api_id, "version_a_prompt": "A", "version_b_prompt": "B"},
        headers=headers,
    )
    assert exp_run.status_code == 200 and "winner" in exp_run.json()

    sim = api_client.post("/api/v1/embeddings/similarity", json={"text1": "Refund 30 days", "text2": "30 days refund"}, headers=headers)
    assert sim.status_code == 200 and "cosine_similarity" in sim.json()
    vec = api_client.post("/api/v1/embeddings/vectorize", json={"text": "hello world"}, headers=headers)
    assert vec.status_code == 200 and vec.json()["non_zero_elements"] >= 1

    assert api_client.post("/api/v1/benchmarks/run", json={"sample_count": 1}, headers=headers).status_code == 200
    assert api_client.get("/api/v1/benchmarks/summary", headers=headers).status_code == 200
    assert api_client.get("/api/v1/research/ablation", headers=headers).status_code == 200

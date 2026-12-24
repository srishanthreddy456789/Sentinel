"""
Checkpoint 2: Tests for Backend Core (exceptions, security), Services
(alert, drift, dvc, healing, mlflow, provider), Database (models, seed),
and Async Workers (job_manager, evaluation_worker).
"""

from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from sentinel.core.exceptions import (
    InvalidCredentialsException,
    InvalidTokenException,
    ModelNotFoundException,
    ProviderApiException,
    SentinelException,
)
from sentinel.core.security import (
    create_access_token,
    decode_access_token,
    decrypt_provider_key,
    encrypt_provider_key,
    generate_sdk_api_key,
    get_password_hash,
    hash_sdk_api_key,
    mask_api_key,
    redact_secrets,
    verify_password,
)
from sentinel.database.database import Base
from sentinel.database.models import (
    ConnectedApi,
    Developer,
    EvaluationRun,
    TestCase as DBTestCase,
    TestSuite as DBTestSuite,
)
from sentinel.services.alert_service import AlertService
from sentinel.services.drift_service import DriftDetectionEngine
from sentinel.services.dvc_service import DVCService
from sentinel.services.healing_service import AutonomousHealingEngine
from sentinel.services.mlflow_service import MLflowService
from sentinel.services.provider_service import ProviderWrapperService
from sentinel.workers import evaluation_worker
from sentinel.workers.job_manager import RedisJobManager


# =============================================================================
# CHECKPOINT 2.1: Core exceptions & security utilities
# =============================================================================


def test_core_exceptions_and_security():
    # CHECKPOINT 2.1a: HTTPException subclasses expose expected status codes
    assert SentinelException("bad", 422).status_code == 422
    assert InvalidCredentialsException().status_code == 401
    assert InvalidTokenException().status_code == 401
    assert ModelNotFoundException("m1").status_code == 404
    assert ProviderApiException("openai", "timeout").status_code == 502

    # CHECKPOINT 2.1b: Password hashing, JWT tokens, Fernet keys, and secret redaction
    pw_hash = get_password_hash("s3cr3t!")
    assert verify_password("s3cr3t!", pw_hash) is True
    assert verify_password("wrong", pw_hash) is False

    tok = create_access_token("dev-1", expires_delta=timedelta(minutes=5))
    assert decode_access_token(tok)["sub"] == "dev-1"
    assert decode_access_token("invalid.jwt.token") is None

    assert encrypt_provider_key("") == ""
    enc = encrypt_provider_key("sk-provider-secret-999")
    assert decrypt_provider_key(enc) == "sk-provider-secret-999"
    assert decrypt_provider_key("corrupt-ciphertext") == ""
    assert decrypt_provider_key("") == ""

    raw_k, prefix, k_hash = generate_sdk_api_key()
    assert raw_k.startswith(prefix)
    assert hash_sdk_api_key(raw_k) == k_hash

    assert mask_api_key("") == ""
    assert mask_api_key("short") == "****"
    assert "****" in mask_api_key("sk_1234567890")
    assert "****" in mask_api_key("sk_sentinel_1234567890abcdef")

    redacted = redact_secrets(
        {
            "api_key": "sk_sentinel_abcdefgh12345678",
            "empty_token": "",
            "logs": ["Bearer abcdefgh12345678", "ok"],
        }
    )
    assert "12345678" not in redacted["api_key"]
    assert redacted["empty_token"] == "[REDACTED]"
    assert "****" in redacted["logs"][0]


# =============================================================================
# CHECKPOINT 2.2: Backend Services (Drift, Healing, Alert, DVC, MLflow, Provider)
# =============================================================================


def test_drift_healing_alert_dvc_and_mlflow_services(tmp_path):
    # CHECKPOINT 2.2a: Statistical drift tests (KS, PSI, KL, empty guards, root cause)
    assert DriftDetectionEngine.calculate_ks_test([], [1.0]) == (0.0, 1.0, False)
    assert DriftDetectionEngine.calculate_psi([], [1.0]) == 0.0
    assert DriftDetectionEngine.calculate_kl_divergence([], [1.0]) == 0.0
    assert DriftDetectionEngine.isolate_root_cause_shap({})[0] == "unknown"

    ks_stat, p_val, drifted = DriftDetectionEngine.calculate_ks_test(
        [0.1, 0.12, 0.11, 0.09, 0.13] * 4,
        [0.9, 0.92, 0.88, 0.95, 0.91] * 4,
    )
    assert drifted is True and ks_stat > 0.3 and p_val < 0.05
    assert DriftDetectionEngine.calculate_psi([0.1, 0.2, 0.3, 0.4], [0.8, 0.9, 0.95, 0.99]) > 0.2
    assert DriftDetectionEngine.calculate_kl_divergence([0.9, 0.1], [0.1, 0.9]) > 0.0
    assert DriftDetectionEngine.isolate_root_cause_shap({"amount": 0.45})[0] == "Data Drift"
    assert DriftDetectionEngine.isolate_root_cause_shap({"amount": 0.10})[0] == "Concept Drift"

    # CHECKPOINT 2.2b: AutonomousHealingEngine threshold optimization & all drift fix branches
    y_true = np.array([1, 1, 1, 0, 0, 0])
    y_probs = np.array([0.85, 0.75, 0.65, 0.25, 0.15, 0.10])
    thresh = AutonomousHealingEngine.optimize_decision_threshold(y_true, y_probs)
    assert 0.1 <= thresh <= 0.9
    for dtype, expected_fix in [
        ("Data Drift", "DVC Retraining"),
        ("Concept Drift", "Threshold Optimization"),
        ("Pipeline Drift", "Fallback Model"),
        ("Hallucination Drift", "Prompt Healed Constraints"),
    ]:
        fix_type, _, _, score_after, _ = AutonomousHealingEngine.heal_model(dtype, "cause", 90.0, 75.0)
        assert fix_type == expected_fix
        assert score_after >= 90.0

    # CHECKPOINT 2.2c: AlertService checks, history, and acknowledgement
    alerts = AlertService()
    alerts.check_and_alert_evaluation(
        {"overall_score": 0.40, "hallucination": 0.50, "toxicity": 0.25, "latency_ms": 4000.0}
    )
    history = alerts.get_alert_history()
    assert len(history) == 4
    assert alerts.acknowledge_alert(history[0]["alert_id"]) is True
    assert alerts.acknowledge_alert("non-existent-id") is False

    # CHECKPOINT 2.2d: DVCService deterministic dataset hashing in tmp_path
    dvc = DVCService(data_root=tmp_path / "data")
    assert dvc.get_dataset_version_hash("golden", "missing.json").startswith("v1-")
    meta = dvc.save_dataset_version("golden", "sample.json", [{"q": "hi"}], description="test")
    assert meta["dataset_version"].startswith("dvc-")
    assert meta["record_count"] == 1

    # CHECKPOINT 2.2e: MLflowService offline fallback logging
    mf = MLflowService(tracking_uri="http://127.0.0.1:59999")
    assert mf.log_evaluation_run("exp", "run", {"m": "llama"}, {"faith": 0.9}) == "local-fallback-run-id"
    assert (
        mf.log_healing_experiment("exp", "v1", "v2", 0.7, 0.9, 0.2, "PROMOTE", "llama")
        == "local-fallback-run-id"
    )


@pytest.mark.asyncio
async def test_provider_service_and_worker_pipeline(tmp_path):
    # CHECKPOINT 2.2f: ProviderWrapperService (Ollama live mock, Ollama fallback, cloud fallback)
    mock_async = MagicMock()
    mock_async.__aenter__ = AsyncMock(return_value=mock_async)
    mock_async.__aexit__ = AsyncMock(return_value=None)
    mock_async.post = AsyncMock(
        return_value=MagicMock(
            status_code=200,
            json=lambda: {"message": {"content": "Local Ollama OK"}, "eval_count": 11},
        )
    )
    with patch("sentinel.services.provider_service.httpx.AsyncClient", return_value=mock_async):
        res_ok = await ProviderWrapperService.invoke_provider("ollama", "llama3.2:1b", "Hello")
        assert res_ok["output"] == "Local Ollama OK"
        assert res_ok["tokens"] == 11

    mock_async.post = AsyncMock(side_effect=ConnectionError("offline"))
    with patch("sentinel.services.provider_service.httpx.AsyncClient", return_value=mock_async):
        res_sim = await ProviderWrapperService.invoke_provider("ollama", "llama3.2:1b", "Hello")
        assert "Simulated evaluation response" in res_sim["output"]

    res_cloud = await ProviderWrapperService.invoke_provider("openai", "gpt-4o-mini", "Hello")
    assert "openai" in res_cloud["output"]

    # CHECKPOINT 2.3: RedisJobManager in-memory queue fallback + evaluation_worker DB execution
    jm = RedisJobManager(redis_url="redis://127.0.0.1:59999/0")
    job = await jm.enqueue_job("evaluation_queue", "SUITE_EVALUATION", {"k": "v"})
    assert job["status"] == "QUEUED"
    fetched = await jm.get_job_status(job["job_id"])
    assert fetched["payload"] == {"k": "v"}
    updated = await jm.update_job_status(job["job_id"], "COMPLETED", result={"score": 0.9})
    assert updated["status"] == "COMPLETED"
    await jm.close()

    # Isolated temp SQLite async DB for process_evaluation_job + seed
    db_file = tmp_path / "worker_test.db"
    test_engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}")
    TestSession = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with TestSession() as db:
        dev = Developer(id="dev-w", email="w@sentinel.dev", password_hash="h", tier="free")
        api = ConnectedApi(id="api-w", developer_id="dev-w", name="Local", provider="ollama", model_name="llama3.2:1b")
        suite = DBTestSuite(id="suite-w", connected_api_id="api-w", name="W Suite")
        case = DBTestCase(id="case-w", test_suite_id="suite-w", input_text="2+2?", expected_output="4", context="Math: 2+2=4.")
        run = EvaluationRun(id="run-w", connected_api_id="api-w", test_suite_id="suite-w", run_name="Run W", status="QUEUED")
        db.add_all([dev, api, suite, case, run])
        await db.commit()

    with patch.object(evaluation_worker, "AsyncSessionLocal", TestSession), patch.object(
        evaluation_worker, "job_manager", jm
    ), patch.object(
        evaluation_worker.ollama_client, "generate_response", AsyncMock(return_value="4")
    ):
        missing_job = await jm.enqueue_job("evaluation_queue", "SUITE_EVALUATION", {})
        await evaluation_worker.process_evaluation_job(missing_job["job_id"], {})
        assert (await jm.get_job_status(missing_job["job_id"]))["status"] == "FAILED"

        run_job = await jm.enqueue_job(
            "evaluation_queue", "SUITE_EVALUATION", {"suite_id": "suite-w", "run_id": "run-w"}
        )
        await evaluation_worker.process_evaluation_job(
            run_job["job_id"], {"suite_id": "suite-w", "run_id": "run-w"}
        )
        done = await jm.get_job_status(run_job["job_id"])
        assert done["status"] == "COMPLETED"
        assert done["result"]["total_cases"] == 1

    await test_engine.dispose()

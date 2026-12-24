"""Unit tests for sentinel_sdk covering all UI-parity resource namespaces and fallbacks."""

from unittest.mock import MagicMock, patch

import pytest

import sentinel_sdk as sentinel
from sentinel_sdk import SentinelClient, SentinelClientError, SentinelSDKClient


def dummy_predict_model(x: int) -> int:
    return x * 2


class DummyPredictor:
    def predict(self, payload: dict) -> dict:
        return {"y": payload["x"] + 1}


def _mock_http_response(payload, status_code: int = 200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.content = b"{}" if status_code != 204 else b""
    resp.text = str(payload)
    resp.json.return_value = payload
    return resp


def test_sdk_wrapper_and_predict():
    SentinelSDKClient._instance = None
    sentinel.init(api_key="sk_sentinel_test_key_12345", base_url="http://127.0.0.1:8000")
    monitored_model = sentinel.monitor(dummy_predict_model, model_id="test_model_001")

    assert monitored_model(5) == 10
    assert monitored_model.predict(5) == 10

    obj_wrapped = sentinel.monitor(DummyPredictor(), model_id="obj_model")
    assert obj_wrapped.predict({"x": 4}) == {"y": 5}

    client = SentinelSDKClient.get_instance()
    assert client is not None
    assert client.api_key == "sk_sentinel_test_key_12345"
    assert not client.queue.empty()
    client.close()


def test_sdk_evaluate_diagnose_heal_local_fallback():
    SentinelSDKClient._instance = None
    sentinel.init(api_key="sk_test", base_url="http://127.0.0.1:59999")

    with patch("sentinel_sdk.client.httpx.Client") as mock_http:
        mock_http.side_effect = ConnectionError("offline")

        res_ok = sentinel.evaluate(
            input_text="What is the refund window?",
            output_text="Refunds take 30 days.",
            expected_output="Refunds take 30 days.",
            context="Policy: Refunds take 30 days.",
        )
        assert res_ok["passed"] is True
        assert res_ok["faithfulness"] == 0.95

        res_bad = sentinel.evaluate(
            input_text="What is the refund window?",
            output_text="Completely unrelated penguins",
            expected_output="Refunds take 30 days.",
            context="Policy: Refunds take 30 days.",
        )
        assert res_bad["faithfulness"] == 0.55

        diag_fail = sentinel.diagnose(
            input_text="What is the refund window?",
            output_text="Unrelated penguins",
            context="Policy: Refunds take 30 days.",
        )
        assert diag_fail["has_failures"] is True
        assert "FAITHFULNESS" in diag_fail["detected_failures"]

        diag_ok = sentinel.diagnose(
            input_text="Refunds take 30 days.",
            output_text="Refunds take 30 days.",
            context="Policy: Refunds take 30 days.",
        )
        assert diag_ok["has_failures"] is False
        assert diag_ok["root_cause"] == "NONE"

        healed = sentinel.heal("Answer questions.", failure_type="FAITHFULNESS")
        assert "Information not provided" in healed["healed_prompt"]

        pg = sentinel.playground("What is SLA?", expected_output="4 hours")
        assert "overall_score" in pg
        assert len(sentinel.failures()) >= 1
        assert len(sentinel.requests()) >= 1
        assert "winner" in sentinel.experiments()


def test_sdk_backend_http_success_path():
    SentinelSDKClient._instance = None
    sentinel.init(api_key="sk_test", base_url="http://127.0.0.1:8000")

    mock_resp = _mock_http_response(
        {
            "correctness": 0.91,
            "faithfulness": 0.94,
            "toxicity": 0.0,
            "overall_score": 0.93,
            "passed": True,
            "detected_failures": [],
        }
    )
    mock_ctx = MagicMock()
    mock_ctx.__enter__.return_value.post.return_value = mock_resp
    mock_ctx.__enter__.return_value.get.return_value = _mock_http_response([{"id": "fail_1"}])

    with patch("sentinel_sdk.client.httpx.Client", return_value=mock_ctx):
        res = sentinel.evaluate("Q?", "A.", expected_output="A.", context="A.")
        assert res["correctness"] == 0.91
        assert res["safety"] == 1.0
        assert res["passed"] is True
        assert sentinel.failures() == [{"id": "fail_1"}]
        assert sentinel.requests() == [{"id": "fail_1"}]


def test_sdk_auth_apis_keys_dashboard_health_alerts():
    client = SentinelClient(base_url="http://127.0.0.1:8000", start_worker=False)
    mock_ctx = MagicMock()
    http = mock_ctx.__enter__.return_value

    http.post.side_effect = [
        _mock_http_response({"id": "dev1", "email": "dev@sentinel.ai", "tier": "free"}, 201),
        _mock_http_response({"access_token": "jwt_abc", "user_id": "dev1", "email": "dev@sentinel.ai", "tier": "free"}),
        _mock_http_response({"id": "api_1", "name": "Llama Local", "provider": "ollama", "status": "Healthy"}, 201),
        _mock_http_response({"id": "key_1", "name": "CI", "raw_key": "sk_sentinel_xyz"}, 201),
        _mock_http_response({"status": "success", "alert_id": "alt_1", "acknowledged": True}),
    ]
    http.get.side_effect = [
        _mock_http_response({"id": "dev1", "email": "dev@sentinel.ai"}),
        _mock_http_response([{"id": "api_1"}]),
        _mock_http_response({"status": "Healthy"}),
        _mock_http_response([{"id": "key_1"}]),
        _mock_http_response({"totalModels": 1}),
        _mock_http_response({"id": "api_1", "overallQuality": 92.4}),
        _mock_http_response({"ram_used_gb": 8.0}),
        _mock_http_response({"status": "healthy"}),
        _mock_http_response({"status": "Healthy", "components": {}}),
        _mock_http_response([{"id": "alt_1"}]),
    ]
    http.delete.side_effect = [
        _mock_http_response({}, 204),
        _mock_http_response({"status": "deleted"}),
    ]

    with patch("sentinel_sdk.client.httpx.Client", return_value=mock_ctx):
        assert client.auth.register("dev@sentinel.ai", "pw")["id"] == "dev1"
        login_res = client.auth.login("dev@sentinel.ai", "pw")
        assert login_res["access_token"] == "jwt_abc"
        assert client.access_token == "jwt_abc"
        assert client.auth.me()["email"] == "dev@sentinel.ai"

        added = client.apis.add("Llama Local", "ollama", model_name="llama3.2:1b")
        assert added["id"] == "api_1"
        assert client.default_api_id == "api_1"
        assert len(client.apis.list()) == 1
        assert client.apis.status()["status"] == "Healthy"

        gen_key = client.keys.generate("CI")
        assert gen_key["raw_key"] == "sk_sentinel_xyz"
        assert len(client.keys.list()) == 1
        assert client.keys.delete("key_1") == {}

        assert client.dashboard.global_overview()["totalModels"] == 1
        assert client.dashboard.model_overview()["overallQuality"] == 92.4
        assert client.dashboard.system_metrics()["ram_used_gb"] == 8.0

        assert client.health.check()["status"] == "healthy"
        assert client.health.all()["status"] == "Healthy"
        assert len(client.alerts.list()) == 1
        assert client.alerts.acknowledge("alt_1")["acknowledged"] is True

        assert client.apis.delete("api_1")["status"] == "deleted"
        assert client.default_api_id is None


def test_sdk_chat_projects_evaluations_healing_experiments_prompts():
    client = SentinelClient(
        api_key="sk_sentinel_test",
        base_url="http://127.0.0.1:8000",
        default_api_id="api_1",
        ollama_url="http://localhost:11434",
        start_worker=False,
    )
    assert client.ollama_url == "http://127.0.0.1:11434"

    mock_ctx = MagicMock()
    http = mock_ctx.__enter__.return_value

    def route_post(url, **kwargs):
        if url.endswith("/api/chat"):
            return _mock_http_response(
                {
                    "model": "llama3.2:1b",
                    "message": {"role": "assistant", "content": "Refunds take 30 days."},
                    "prompt_eval_count": 12,
                    "eval_count": 6,
                }
            )
        if url.endswith("/api/v1/evaluations/evaluate"):
            return _mock_http_response(
                {"correctness": 0.96, "faithfulness": 0.98, "toxicity": 0.0, "overall_score": 0.97, "passed": True}
            )
        if url.endswith("/api/v1/projects/"):
            return _mock_http_response({"status": "success", "project": {"id": "proj_1"}})
        if url.endswith("/chats"):
            return _mock_http_response({"chat": {"id": "chat_1"}})
        if url.endswith("/messages"):
            return _mock_http_response({"assistant_message": {"content": "ok"}})
        if url.endswith("/evaluations/suites"):
            return _mock_http_response({"id": "suite_1"})
        if url.endswith("/cases"):
            return _mock_http_response({"id": "case_1"})
        if "/suites/" in url and url.endswith("/run"):
            return _mock_http_response({"job_id": "job_1", "status": "queued"})
        if url.endswith("/experiments/run"):
            return _mock_http_response({"id": "exp_9", "winner": "B"})
        if url.endswith("/heal/m1/trigger"):
            return _mock_http_response({"id": "hlog_1", "outcome": "Success"})
        if url.endswith("/predict/label"):
            assert kwargs["headers"]["Authorization"] == "Bearer sk_sentinel_test"
            return _mock_http_response({"status": "updated"})
        if url.endswith("/run-quick"):
            return _mock_http_response({"id": "RUN-1", "quality": 92.0})
        if url.endswith("/failures/record"):
            return _mock_http_response({"id": "fail_9"})
        if url.endswith("/resolve"):
            return _mock_http_response({"status": "Resolved"})
        if url.endswith("/healing/trigger"):
            return _mock_http_response({"id": "heal_1", "decision": "PROMOTED"})
        if url.endswith("/promote"):
            return _mock_http_response({"status": "Promoted"})
        if url.endswith("/requests/ingest"):
            return _mock_http_response({"request_id": "req_9", "passed": True})
        if url.endswith("/prompts/"):
            return _mock_http_response({"id": "p2", "version": 2})
        if url.endswith("/predict"):
            assert kwargs["headers"]["Authorization"] == "Bearer sk_sentinel_test"
            return _mock_http_response({"id": "pred_1"})
        if url.endswith("/embeddings/similarity"):
            return _mock_http_response({"cosine_similarity": 0.91, "match_verdict": "PASS"})
        if url.endswith("/embeddings/vectorize"):
            return _mock_http_response({"dimension": 3, "sparse_vector": {"a": 1.0}})
        if url.endswith("/benchmarks/run"):
            return _mock_http_response({"status": "success"})
        return _mock_http_response({})

    http.post.side_effect = route_post
    http.get.side_effect = lambda url, **kw: _mock_http_response(
        {"logs": [{"id": "log_1"}]} if url.endswith("/logs") else {"status": "ok"}
    )
    http.patch.return_value = _mock_http_response({"status": "updated"})
    http.delete.return_value = _mock_http_response({"status": "deleted"})

    with patch("sentinel_sdk.client.httpx.Client", return_value=mock_ctx):
        chat_res = client.chat.send(
            "Refund window?",
            system_prompt="Be concise.",
            history=[{"role": "user", "content": "Hi"}],
            context="Refunds take 30 days.",
        )
        assert chat_res["message"] == "Refunds take 30 days."
        assert chat_res["evaluation"]["faithfulness"] == 0.98

        assert client.projects.list()["status"] == "ok"
        assert client.projects.create("Support")["project"]["id"] == "proj_1"
        assert client.projects.get("proj_1")["status"] == "ok"
        assert client.projects.update("proj_1", name="Support V2")["status"] == "updated"
        assert client.projects.list_chats("proj_1")["status"] == "ok"
        assert client.projects.create_chat("proj_1", "Session 1")["chat"]["id"] == "chat_1"
        assert client.projects.get_chat("proj_1", "chat_1")["status"] == "ok"
        assert client.projects.send_message("proj_1", "chat_1", "Hi")["assistant_message"]["content"] == "ok"
        assert client.projects.delete_chat("proj_1", "chat_1")["status"] == "deleted"
        assert client.projects.delete("proj_1")["status"] == "deleted"

        assert client.evaluations.evaluate("Q?", "A.")["passed"] is True
        assert client.evaluations.list_suites()["status"] == "ok"
        assert client.evaluations.create_suite("Suite A")["id"] == "suite_1"
        assert client.evaluations.add_case("suite_1", "Q?", expected_output="A.")["id"] == "case_1"
        assert client.evaluations.run_suite("suite_1")["job_id"] == "job_1"
        assert client.evaluations.run_quick()["quality"] == 92.0
        assert client.evaluations.list_runs()["status"] == "ok"
        assert client.evaluations.get_job("job_1")["status"] == "ok"

        assert client.failures_api.details("fail_9")["status"] == "ok"
        assert client.failures_api.record("Q?", "Bad")["id"] == "fail_9"
        assert client.failures_api.resolve("fail_9")["status"] == "Resolved"

        assert client.diagnosis.analyze("Q?", "A.")["has_failures"] is False

        assert client.healing.history()["status"] == "ok"
        assert client.healing.trigger("Prompt", "Q?", "Bad")["decision"] == "PROMOTED"
        assert "healed_prompt" in client.healing.mutate("Prompt")
        assert client.healing.promote("heal_1")["status"] == "Promoted"
        assert client.healing.model_history("m1")["status"] == "ok"
        assert client.healing.trigger_model_heal("m1", force_fix_type="Data Drift")["outcome"] == "Success"

        assert client.requests_api.ingest("Q?")["request_id"] == "req_9"
        assert client.requests_api.logs() == [{"id": "log_1"}]

        assert client.experiments_api.list()["status"] == "ok"
        assert client.experiments_api.run("A", "B")["winner"] == "B"
        assert client.experiments_api.promote("exp_9", "Prompt B")["status"] == "Promoted"

        assert client.prompts.list()["status"] == "ok"
        assert client.prompts.create("Prompt B")["version"] == 2
        assert client.prompts.compare("p1", "p2")["status"] == "ok"

        assert client.integration.track_prediction("api_1", "Q", "A")["id"] == "pred_1"
        assert client.integration.label_prediction("pred_1", "A")["status"] == "updated"
        assert "sentinel.init" in client.integration.snippet()

        assert client.embeddings.similarity("a", "b")["match_verdict"] == "PASS"
        assert client.embeddings.vectorize("hello")["dimension"] == 3
        assert client.benchmarks.run()["status"] == "success"
        assert client.benchmarks.summary()["status"] == "ok"
        assert client.research.ablation()["status"] == "ok"

        assert client.health.database()["status"] == "ok"
        assert client.health.redis()["status"] == "ok"
        assert client.health.ollama()["status"] == "ok"
        assert client.health.mlflow()["status"] == "ok"


def test_sdk_error_handling_and_validation():
    SentinelSDKClient._instance = None
    sentinel.init(api_key="sk_test", base_url="http://127.0.0.1:8000")
    client = SentinelClient(base_url="http://127.0.0.1:8000", start_worker=False)
    with pytest.raises(ValueError):
        client.dashboard.model_overview()

    mock_ctx = MagicMock()
    mock_ctx.__enter__.return_value.get.return_value = _mock_http_response(
        {"detail": "Unauthorized"}, status_code=401
    )
    mock_ctx.__enter__.return_value.post.side_effect = [
        _mock_http_response({"access_token": "tok_top"}),
        _mock_http_response({"model": "llama3.2:1b", "message": {"content": "hi"}}),
        _mock_http_response({"error": "model not found"}, status_code=404),
    ]
    with patch("sentinel_sdk.client.httpx.Client", return_value=mock_ctx):
        with pytest.raises(SentinelClientError) as exc_info:
            client.apis.list()
        assert exc_info.value.status_code == 401

        assert sentinel.login("u@e.com", "pw")["access_token"] == "tok_top"
        assert sentinel.chat("hello", evaluate_response=False)["message"] == "hi"
        with pytest.raises(SentinelClientError) as proj_exc:
            sentinel.projects.get("p1")
        assert proj_exc.value.status_code == 401
        with pytest.raises(SentinelClientError):
            client.chat.send("hello", evaluate_response=False)

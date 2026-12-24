"""Unit tests for sentinel_sdk (client, wrapper, evaluate, diagnose, heal, fallback)."""

from unittest.mock import MagicMock, patch

import sentinel_sdk as sentinel
from sentinel_sdk.client import SentinelSDKClient


def dummy_predict_model(x: int) -> int:
    return x * 2


class DummyPredictor:
    def predict(self, payload: dict) -> dict:
        return {"y": payload["x"] + 1}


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

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "correctness": 0.91,
        "faithfulness": 0.94,
        "toxicity": 0.0,
        "overall_score": 0.93,
        "passed": True,
        "detected_failures": [],
    }
    mock_ctx = MagicMock()
    mock_ctx.__enter__.return_value.post.return_value = mock_resp
    mock_ctx.__enter__.return_value.get.return_value = MagicMock(
        status_code=200, json=lambda: [{"id": "fail_1"}]
    )

    with patch("sentinel_sdk.client.httpx.Client", return_value=mock_ctx):
        res = sentinel.evaluate("Q?", "A.", expected_output="A.", context="A.")
        assert res["correctness"] == 0.91
        assert res["safety"] == 1.0
        assert res["passed"] is True
        assert sentinel.failures() == [{"id": "fail_1"}]
        assert sentinel.requests() == [{"id": "fail_1"}]

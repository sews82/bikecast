"""시험 코드. 실행: 저장소 최상위에서 `pytest -q`

AWS 없이 돌아가도록 SageMaker 호출은 가짜 함수로 바꿔 시험하고,
추론 함수(model_fn 등)는 작은 가짜 데이터로 학습한 모델로 시험한다.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "model"))

import handler  # noqa: E402
import train as bike_model  # noqa: E402
from validation import ValidationError, validate_input  # noqa: E402

EVENTS = ROOT / "tests" / "events"


def load(name):
    return json.loads((EVENTS / name).read_text(encoding="utf-8"))


def good_input():
    return json.loads(load("ok.json")["body"])["input"]


# ---- 1. 입력 검증 ----

def test_valid_input_passes():
    assert validate_input(good_input())["hour"] == 8


@pytest.mark.parametrize("field,value", [
    ("humidity_pct", 150),
    ("hour", 24),
    ("hour", 7.5),
    ("temperature_c", "warm"),
    ("season", "Monsoon"),
    ("holiday", "no"),
])
def test_invalid_values_rejected(field, value):
    data = good_input()
    data[field] = value
    with pytest.raises(ValidationError):
        validate_input(data)


def test_missing_field_rejected():
    data = good_input()
    del data["season"]
    with pytest.raises(ValidationError):
        validate_input(data)


# ---- 2. Lambda 핸들러 (SageMaker 호출은 가짜로 대체) ----

def test_ok_request_returns_200(monkeypatch):
    monkeypatch.setattr(handler, "_invoke_endpoint", lambda clean: (321, "rf-test-000000000000"))
    res = handler.lambda_handler(load("ok.json"), None)
    body = json.loads(res["body"])
    assert res["statusCode"] == 200
    assert body["request_id"] == "req-0001"
    assert body["prediction"] == 321
    assert body["model_version"] == "rf-test-000000000000"
    assert body["error"] is None


def test_bad_request_returns_400_without_calling_endpoint(monkeypatch):
    def must_not_call(clean):
        raise AssertionError("검증 실패 요청은 Endpoint를 호출하면 안 됩니다")
    monkeypatch.setattr(handler, "_invoke_endpoint", must_not_call)
    res = handler.lambda_handler(load("bad.json"), None)
    body = json.loads(res["body"])
    assert res["statusCode"] == 400
    assert body["error"]["type"] == "VALIDATION_ERROR"


def test_broken_json_returns_400():
    res = handler.lambda_handler({"body": "{not json"}, None)
    assert res["statusCode"] == 400


def test_base64_body_is_decoded(monkeypatch):
    import base64
    monkeypatch.setattr(handler, "_invoke_endpoint", lambda clean: (100, "rf-test-000000000000"))
    raw = load("ok.json")["body"]
    event = {"body": base64.b64encode(raw.encode("utf-8")).decode("ascii"), "isBase64Encoded": True}
    res = handler.lambda_handler(event, None)
    assert res["statusCode"] == 200


def test_endpoint_down_returns_503(monkeypatch):
    def down(clean):
        raise handler.UpstreamError("Could not find endpoint")
    monkeypatch.setattr(handler, "_invoke_endpoint", down)
    res = handler.lambda_handler(load("ok.json"), None)
    body = json.loads(res["body"])
    assert res["statusCode"] == 503
    assert body["error"]["type"] == "MODEL_UNAVAILABLE"


# ---- 2-1. 조회 API (GET /predictions/{request_id}, DynamoDB는 가짜로 대체) ----

def get_event(request_id):
    return {
        "routeKey": "GET /predictions/{request_id}",
        "requestContext": {"http": {"method": "GET"}},
        "pathParameters": {"request_id": request_id} if request_id is not None else None,
    }


def test_lookup_found_returns_200_with_plain_numbers(monkeypatch):
    from decimal import Decimal
    monkeypatch.setattr(handler, "TABLE_NAME", "bike_predictions")
    stored = {"request_id": "req-0001", "prediction": Decimal("885"),
              "latency_ms": Decimal("2869.2"), "input": {"hour": Decimal("8"), "holiday": False}}
    monkeypatch.setattr(handler, "_load", lambda rid: stored if rid == "req-0001" else None)
    res = handler.lambda_handler(get_event("req-0001"), None)
    body = json.loads(res["body"])
    assert res["statusCode"] == 200
    assert body["record"]["prediction"] == 885
    assert body["record"]["latency_ms"] == 2869.2
    assert body["record"]["input"]["hour"] == 8
    assert body["error"] is None


def test_lookup_unknown_id_returns_404(monkeypatch):
    monkeypatch.setattr(handler, "TABLE_NAME", "bike_predictions")
    monkeypatch.setattr(handler, "_load", lambda rid: None)
    res = handler.lambda_handler(get_event("no-such-id"), None)
    assert res["statusCode"] == 404
    assert json.loads(res["body"])["error"]["type"] == "NOT_FOUND"


def test_lookup_without_id_returns_400(monkeypatch):
    monkeypatch.setattr(handler, "TABLE_NAME", "bike_predictions")
    res = handler.lambda_handler(get_event(None), None)
    assert res["statusCode"] == 400


def test_lookup_does_not_call_endpoint(monkeypatch):
    def must_not_call(clean):
        raise AssertionError("조회는 Endpoint를 호출하면 안 됩니다")
    monkeypatch.setattr(handler, "_invoke_endpoint", must_not_call)
    monkeypatch.setattr(handler, "TABLE_NAME", "bike_predictions")
    monkeypatch.setattr(handler, "_load", lambda rid: {"request_id": rid})
    assert handler.lambda_handler(get_event("req-0001"), None)["statusCode"] == 200


# ---- 3. SageMaker 추론 함수 (model_fn -> input_fn -> predict_fn -> output_fn) ----

@pytest.fixture(scope="module")
def model_dir(tmp_path_factory):
    rng = np.random.default_rng(0)
    n = 400
    hour = rng.integers(0, 24, n)
    temp = rng.uniform(-10, 35, n)
    df = pd.DataFrame({
        "Rented Bike Count": (200 + 40 * hour + 15 * temp).clip(0).astype(int),
        "Hour": hour, "Temperature(°C)": temp, "Humidity(%)": rng.integers(10, 100, n),
        "Wind speed (m/s)": rng.uniform(0, 5, n), "Dew point temperature(°C)": temp - 5,
        "Rainfall(mm)": rng.uniform(0, 3, n), "Snowfall (cm)": 0.0,
        "Seasons": rng.choice(["Winter", "Spring", "Summer", "Autumn"], n),
        "Holiday": rng.choice(["Holiday", "No Holiday"], n), "Functioning Day": "Yes",
    })
    tmp = tmp_path_factory.mktemp("sm")
    csv = tmp / "fake.csv"
    df.to_csv(csv, index=False)
    out = tmp / "model"
    bike_model.train(str(csv), str(out))
    return str(out)


def test_inference_round_trip(model_dir):
    model = bike_model.model_fn(model_dir)
    body = json.dumps({"instances": [good_input()]})
    data = bike_model.input_fn(body, "application/json")
    result = bike_model.predict_fn(data, model)
    text, content_type = bike_model.output_fn(result, "application/json")
    out = json.loads(text)
    assert content_type == "application/json"
    assert isinstance(out["predictions"][0], int) and out["predictions"][0] >= 0
    assert out["model_version"].startswith("rf-")


def test_inference_rejects_other_content_type(model_dir):
    with pytest.raises(ValueError):
        bike_model.input_fn("1,2,3", "text/csv")

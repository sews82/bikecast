"""정상·오류 요청 시험. 실행: 저장소 최상위에서 `pytest -q`

model/artifacts/model.joblib이 있어야 한다 (python model/train.py 먼저 실행).
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))

from handler import lambda_handler  # noqa: E402
from validation import ValidationError, validate_input  # noqa: E402

EVENTS = ROOT / "tests" / "events"
MODEL = ROOT / "model" / "artifacts" / "model.joblib"


def load(name):
    return json.loads((EVENTS / name).read_text(encoding="utf-8"))


def good_input():
    return json.loads(load("ok.json")["body"])["input"]


# ---- 검증 단위 시험 (모델 없이 실행 가능) ----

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


# ---- 핸들러 시험 (API Gateway 이벤트 형태) ----

@pytest.mark.skipif(not MODEL.exists(), reason="먼저 python model/train.py 실행")
def test_ok_request_returns_200(monkeypatch):
    monkeypatch.chdir(ROOT)
    res = lambda_handler(load("ok.json"), None)
    body = json.loads(res["body"])
    assert res["statusCode"] == 200
    assert body["request_id"] == "req-0001"
    assert isinstance(body["prediction"], int) and body["prediction"] >= 0
    assert body["error"] is None


def test_bad_request_returns_400():
    res = lambda_handler(load("bad.json"), None)
    body = json.loads(res["body"])
    assert res["statusCode"] == 400
    assert body["error"]["type"] == "VALIDATION_ERROR"
    assert body["request_id"] == "req-0002"


def test_broken_json_returns_400():
    res = lambda_handler({"body": "{not json"}, None)
    assert res["statusCode"] == 400

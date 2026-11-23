"""Lambda 진입점: 검증 -> 예측 -> 저장 -> 응답 -> 로그.

환경변수
  MODEL_S3_URI   s3://<버킷>/models/<model_version>/model.joblib (없으면 MODEL_LOCAL_PATH 사용)
  MODEL_LOCAL_PATH  로컬 시험용 모델 경로 (기본값: model/artifacts/model.joblib)
  MODEL_VERSION  응답과 로그에 남길 모델 버전 (예: rf-20261129-a1b2c3d4e5f6)
  TABLE_NAME     DynamoDB 테이블 이름 (없으면 저장을 건너뜀: 로컬 시험용)
"""
import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import joblib
import pandas as pd

from validation import ValidationError, validate_input

logger = logging.getLogger()
logger.setLevel(logging.INFO)

MODEL_VERSION = os.environ.get("MODEL_VERSION", "local-dev")
TABLE_NAME = os.environ.get("TABLE_NAME")

_model = None  # 콜드 스타트 때 한 번만 불러와서 재사용한다


def _load_model():
    global _model
    if _model is not None:
        return _model
    s3_uri = os.environ.get("MODEL_S3_URI")
    if s3_uri:
        import boto3  # Lambda 런타임에 기본 포함

        bucket, key = s3_uri.removeprefix("s3://").split("/", 1)
        local = "/tmp/model.joblib"
        boto3.client("s3").download_file(bucket, key, local)
        _model = joblib.load(local)
    else:
        _model = joblib.load(os.environ.get("MODEL_LOCAL_PATH", "model/artifacts/model.joblib"))
    return _model


def _save(record):
    if not TABLE_NAME:
        return
    import boto3

    # DynamoDB는 float를 받지 않으므로 Decimal로 바꾼다
    item = json.loads(json.dumps(record), parse_float=Decimal)
    boto3.resource("dynamodb").Table(TABLE_NAME).put_item(Item=item)


def _response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def lambda_handler(event, context):
    started = time.perf_counter()
    request_id = None
    try:
        # API Gateway 프록시 통합이면 body가 문자열로 들어온다
        payload = event.get("body", event) if isinstance(event, dict) else event
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError:
                raise ValidationError("요청 본문이 올바른 JSON이 아닙니다")
        if not isinstance(payload, dict):
            raise ValidationError("요청 본문은 JSON 객체여야 합니다")

        request_id = str(payload.get("request_id") or uuid.uuid4())
        clean = validate_input(payload.get("input"))

        pred = float(_model_predict(clean))
        prediction = max(0, round(pred))
        latency_ms = round((time.perf_counter() - started) * 1000, 1)

        _save({
            "request_id": request_id,
            "input": clean,
            "prediction": prediction,
            "model_version": MODEL_VERSION,
            "status": "success",
            "latency_ms": latency_ms,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        _log(request_id, "success", latency_ms)
        return _response(200, {
            "request_id": request_id,
            "prediction": prediction,
            "model_version": MODEL_VERSION,
            "latency_ms": latency_ms,
            "error": None,
        })

    except ValidationError as e:
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        _log(request_id, "error", latency_ms, "VALIDATION_ERROR")
        return _response(400, {
            "request_id": request_id,
            "prediction": None,
            "model_version": MODEL_VERSION,
            "latency_ms": latency_ms,
            "error": {"type": "VALIDATION_ERROR", "message": str(e)},
        })
    except Exception:
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        logger.exception("internal error")
        _log(request_id, "error", latency_ms, "INTERNAL_ERROR")
        return _response(500, {
            "request_id": request_id,
            "prediction": None,
            "model_version": MODEL_VERSION,
            "latency_ms": latency_ms,
            "error": {"type": "INTERNAL_ERROR", "message": "서버 내부 오류가 발생했습니다"},
        })


def _model_predict(clean):
    frame = pd.DataFrame([clean])
    return _load_model().predict(frame)[0]


def _log(request_id, status, latency_ms, error_type=None):
    # CloudWatch Logs에서 request_id로 검색할 수 있도록 한 줄 JSON으로 남긴다
    logger.info(json.dumps({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "request_id": request_id,
        "status": status,
        "model_version": MODEL_VERSION,
        "error_type": error_type,
        "latency_ms": latency_ms,
    }, ensure_ascii=False))

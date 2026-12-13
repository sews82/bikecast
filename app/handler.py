"""Lambda 진입점

  POST /predict                     검증 -> SageMaker Endpoint 호출 -> 저장 -> 응답 -> 로그
  GET  /predictions/{request_id}    DynamoDB에 저장된 예측 기록 한 건을 조회

Lambda는 boto3만 쓰므로(런타임에 기본 포함) app/ 폴더를 ZIP으로 묶어 배포합니다.

환경변수
  ENDPOINT_NAME  SageMaker 실시간 Endpoint 이름 (예: bikecast-endpoint)
  TABLE_NAME     DynamoDB 테이블 이름 (없으면 저장을 건너뜀: 로컬 시험용)
"""
import base64
import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from validation import ValidationError, validate_input

logger = logging.getLogger()
logger.setLevel(logging.INFO)

ENDPOINT_NAME = os.environ.get("ENDPOINT_NAME", "bikecast-endpoint")
TABLE_NAME = os.environ.get("TABLE_NAME")

_runtime = None


class UpstreamError(Exception):
    """SageMaker Endpoint 호출 실패 (Endpoint 꺼짐, 권한 없음 등)."""


def _invoke_endpoint(clean):
    """SageMaker Endpoint에 한 건을 보내고 (예측값, model_version)을 돌려준다."""
    global _runtime
    import boto3
    from botocore.exceptions import BotoCoreError, ClientError

    if _runtime is None:
        _runtime = boto3.client("sagemaker-runtime")
    try:
        res = _runtime.invoke_endpoint(
            EndpointName=ENDPOINT_NAME,
            ContentType="application/json",
            Accept="application/json",
            Body=json.dumps({"instances": [clean]}),
        )
    except (ClientError, BotoCoreError) as e:
        raise UpstreamError(str(e))
    body = json.loads(res["Body"].read())
    return body["predictions"][0], body["model_version"]


def _save(record):
    if not TABLE_NAME:
        return
    import boto3

    # DynamoDB는 float를 받지 않으므로 Decimal로 바꾼다
    item = json.loads(json.dumps(record), parse_float=Decimal)
    boto3.resource("dynamodb").Table(TABLE_NAME).put_item(Item=item)


def _load(request_id):
    """DynamoDB에서 request_id로 한 건을 읽는다. 없으면 None."""
    import boto3

    res = boto3.resource("dynamodb").Table(TABLE_NAME).get_item(Key={"request_id": request_id})
    return res.get("Item")


def _plain(value):
    """DynamoDB가 돌려준 Decimal을 JSON에 넣을 수 있는 int/float로 바꾼다."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def _response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def _error(status_code, request_id, started, error_type, message):
    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    _log(request_id, "error", latency_ms, None, error_type)
    return _response(status_code, {
        "request_id": request_id,
        "prediction": None,
        "model_version": None,
        "latency_ms": latency_ms,
        "error": {"type": error_type, "message": message},
    })


def _method(event):
    if not isinstance(event, dict):
        return None
    return ((event.get("requestContext") or {}).get("http") or {}).get("method")


def lambda_handler(event, context):
    # API Gateway(HTTP API)는 requestContext.http.method에 요청 방식을 담아 보낸다
    if _method(event) == "GET":
        return _get_prediction(event)
    return _predict(event)


def _get_prediction(event):
    started = time.perf_counter()
    request_id = ((event.get("pathParameters") or {}).get("request_id") or "").strip()
    try:
        if not request_id:
            return _lookup_error(400, None, started, "VALIDATION_ERROR", "request_id가 필요합니다")
        if not TABLE_NAME:
            return _lookup_error(503, request_id, started, "STORAGE_UNAVAILABLE",
                                 "저장소가 설정되지 않았습니다")
        item = _load(request_id)
        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        if item is None:
            return _lookup_error(404, request_id, started, "NOT_FOUND",
                                 "해당 request_id의 예측 기록이 없습니다")
        _log(request_id, "found", latency_ms, item.get("model_version"), action="lookup")
        return _response(200, {"request_id": request_id, "record": _plain(item), "error": None})
    except Exception:
        logger.exception("lookup error")
        return _lookup_error(500, request_id, started, "INTERNAL_ERROR", "서버 내부 오류가 발생했습니다")


def _lookup_error(status_code, request_id, started, error_type, message):
    latency_ms = round((time.perf_counter() - started) * 1000, 1)
    _log(request_id, "error", latency_ms, None, error_type, action="lookup")
    return _response(status_code, {
        "request_id": request_id,
        "record": None,
        "error": {"type": error_type, "message": message},
    })


def _predict(event):
    started = time.perf_counter()
    request_id = None
    try:
        # API Gateway 프록시 통합이면 body가 문자열로 들어온다
        payload = event.get("body", event) if isinstance(event, dict) else event
        # HTTP API가 본문을 base64로 인코딩해 보낸 경우 되돌린다
        if isinstance(event, dict) and event.get("isBase64Encoded") and isinstance(payload, str):
            payload = base64.b64decode(payload).decode("utf-8")
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError:
                raise ValidationError("요청 본문이 올바른 JSON이 아닙니다")
        if not isinstance(payload, dict):
            raise ValidationError("요청 본문은 JSON 객체여야 합니다")

        request_id = str(payload.get("request_id") or uuid.uuid4())
        clean = validate_input(payload.get("input"))

        prediction, model_version = _invoke_endpoint(clean)
        latency_ms = round((time.perf_counter() - started) * 1000, 1)

        _save({
            "request_id": request_id,
            "input": clean,
            "prediction": prediction,
            "model_version": model_version,
            "endpoint_name": ENDPOINT_NAME,
            "status": "success",
            "latency_ms": latency_ms,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        _log(request_id, "success", latency_ms, model_version)
        return _response(200, {
            "request_id": request_id,
            "prediction": prediction,
            "model_version": model_version,
            "latency_ms": latency_ms,
            "error": None,
        })

    except ValidationError as e:
        return _error(400, request_id, started, "VALIDATION_ERROR", str(e))
    except UpstreamError:
        logger.exception("endpoint error")
        return _error(503, request_id, started, "MODEL_UNAVAILABLE",
                      "예측 모델을 일시적으로 사용할 수 없습니다")
    except Exception:
        logger.exception("internal error")
        return _error(500, request_id, started, "INTERNAL_ERROR", "서버 내부 오류가 발생했습니다")


def _log(request_id, status, latency_ms, model_version, error_type=None, action="predict"):
    # CloudWatch Logs에서 request_id로 검색할 수 있도록 한 줄 JSON으로 남긴다
    logger.info(json.dumps({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "action": action,
        "request_id": request_id,
        "status": status,
        "endpoint_name": ENDPOINT_NAME,
        "model_version": model_version,
        "error_type": error_type,
        "latency_ms": latency_ms,
    }, ensure_ascii=False))

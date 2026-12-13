# API 명세

## POST /predict

### 요청

| 필드 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| request_id | string | 아니오 | 없으면 서버가 UUID를 만듦 |
| input.hour | int | 예 | 0~23 |
| input.temperature_c | number | 예 | -30~45 (℃) |
| input.humidity_pct | number | 예 | 0~100 (%) |
| input.wind_mps | number | 예 | 0~30 (m/s) |
| input.rainfall_mm | number | 예 | 0~100 (mm) |
| input.snowfall_cm | number | 예 | 0~100 (cm) |
| input.season | string | 예 | Winter, Spring, Summer, Autumn |
| input.holiday | boolean | 예 | 공휴일 여부 |
| options | object | 아니오 | 예약 필드 |

### 응답

| 필드 | 설명 |
| --- | --- |
| request_id | 요청 식별자 |
| prediction | 예상 대여 건수 (정수, 오류 시 null) |
| model_version | 결과를 만든 모델 버전 |
| latency_ms | 처리 시간 |
| error | 오류 시 `{type, message}`, 정상 시 null |

### 상태 코드

| 코드 | error.type | 상황 |
| --- | --- | --- |
| 200 | - | 정상 |
| 400 | VALIDATION_ERROR | 필드 누락, 범위·형식 오류, 잘못된 JSON |
| 503 | MODEL_UNAVAILABLE | SageMaker Endpoint가 꺼져 있거나 호출 실패 |
| 500 | INTERNAL_ERROR | 그 밖의 서버 오류 |

### 호출 예시

```bash
curl -s -X POST "<API_URL>/predict" -H "Content-Type: application/json" \
  -d @tests/events/ok_body.json
```

## GET /predictions/{request_id}

`POST /predict`가 DynamoDB(`bike_predictions`)에 저장한 기록 한 건을 돌려줍니다. SageMaker Endpoint를 호출하지 않으므로 **Endpoint가 꺼져 있어도 조회할 수 있습니다.**

### 응답

| 필드 | 설명 |
| --- | --- |
| request_id | 조회한 요청 식별자 |
| record | 저장된 기록: input, prediction, model_version, endpoint_name, status, latency_ms, created_at(UTC) |
| error | 오류 시 `{type, message}`, 정상 시 null |

### 상태 코드

| 코드 | error.type | 상황 |
| --- | --- | --- |
| 200 | - | 기록 있음 |
| 400 | VALIDATION_ERROR | request_id가 비어 있음 |
| 404 | NOT_FOUND | 해당 request_id로 저장된 기록이 없음 (400 오류 요청은 저장되지 않음) |
| 500 | INTERNAL_ERROR | 그 밖의 서버 오류 |

### 호출 예시

```bash
curl -s "<API_URL>/predictions/req-0001"
```

## CORS (웹 화면용)

`web/index.html`이 브라우저에서 API를 부를 수 있도록 API Gateway에 CORS를 설정합니다 (`cloudshell/setup_ui.sh`).

| 항목 | 값 |
| --- | --- |
| AllowOrigins | `*` |
| AllowMethods | GET, POST, OPTIONS |
| AllowHeaders | content-type |

CORS를 설정하면 API Gateway가 사전 요청(OPTIONS)에 자동으로 응답하고, Lambda가 돌려주는 CORS 헤더는 무시합니다.

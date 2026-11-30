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

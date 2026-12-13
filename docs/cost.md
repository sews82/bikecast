# 비용

SageMaker 실시간 Endpoint는 **켜져 있는 시간**만큼 과금되므로, 비용의 대부분은 Endpoint 가동 시간이 결정합니다.
그래서 "시험·시연할 때만 켜고 바로 삭제"를 운영 규칙으로 정했습니다. Lambda, API Gateway, DynamoDB(온디맨드)는
요청 수만큼, S3는 저장량만큼 과금되어 이 프로젝트 규모에서는 작습니다.

## 실제 사용 기록

| 날짜 (KST) | 자원 | 사용 | 근거 |
| --- | --- | --- | --- |
| 2026-11-30 | SageMaker 학습 작업 (ml.m5.large) | 과금 시간 119초 | `model/metrics.json`의 billable_seconds |
| 2026-12-07 | SageMaker 학습 작업 (ml.m5.large) | 재학습 1회 (과금 시간 미기록) | model_version `rf-20261207-1f665e9112bb` |
| 2026-12-07 | Endpoint (ml.m5.large) 1차 | 약 10:34~10:40 배포·호출·삭제 | `docs/evidence/06`, `07` |
| 2026-12-07 | Endpoint 2차 | API 시험 10:59~11:07 호출 기록, 삭제 시각 기록 없음 | 12/13 확인 시 Endpoint 0개 |
| 2026-12-14 | Endpoint 3차 | 약 05:42 배포 시작 ~ 05:51 삭제 (시연 녹화) | 녹화 05:48 예측 기록, `docs/evidence/10a` |

## 청구 금액

| 기간 | 금액 (USD) | 확인 방법 |
| --- | --- | --- |
| 2026년 12월 | [Billing 콘솔에서 확인해 적기] | Billing and Cost Management → 청구서, 서비스별 SageMaker 항목 |

참고: 11월 청구 $14.49는 이 프로젝트가 아니라 3주차 실습 EC2(t3.micro)를 끄지 않아 약 692시간 가동된 비용이었습니다.
이후 예산 알림 `bikecast-monthly`($10)를 설정하고, 사용 후 바로 삭제하는 규칙을 지켰습니다.

## 운영 규칙

1. Endpoint는 시험·시연 직전에 배포하고, 끝나면 `python3 sagemaker/cleanup.py` 후 `list-endpoints` 결과 0 확인
2. 학습은 `--skip-deploy`로 학습만 실행 (Endpoint 비용 없음)
3. 예산 알림 $10 초과 시 이메일

# 아키텍처

```
사용자(curl/Postman)
   │ 1. POST /predict
   ▼
API Gateway ── 2. 호출 권한(lambda:InvokeFunction) ──▶ Lambda (ECR 컨테이너 이미지)
                                                       ├─ 3. S3 models/ 에서 모델 읽기
                                                       ├─ 4. DynamoDB bike_predictions 저장
                                                       └─ 5. CloudWatch Logs 기록
```

- 배포 경로: C (API Gateway + Lambda)
- 선택 이유: 호출 시에만 실행·과금, 1인 관리 자원 최소화, 7주차 실습 구조 재사용
- 구성도 그림은 계획서 6장의 그림을 내보내 `docs/architecture.png`로 저장합니다.

## IAM 경계

| 주체 | 권한 | 범위 |
| --- | --- | --- |
| API Gateway | lambda:InvokeFunction (Lambda 리소스 정책) | bikecast 함수 |
| Lambda 실행 역할 | s3:GetObject | `<버킷>/models/*` |
| Lambda 실행 역할 | dynamodb:PutItem, GetItem | bike_predictions 테이블 |
| Lambda 실행 역할 | logs:CreateLogGroup/Stream, PutLogEvents | `/aws/lambda/bikecast*` |

정책 원문: `infra/iam-policy.json`

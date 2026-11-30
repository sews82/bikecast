# 아키텍처

```
[학습]  S3 data/v1/SeoulBikeData.csv ──▶ SageMaker 학습 작업(scikit-learn 1.2-1 컨테이너, model/train.py)
                                              └─▶ S3 models/.../model.tar.gz (model.joblib + metrics.json)

[추론]  사용자(curl/Postman)
          │ 1. POST /predict
          ▼
        API Gateway ── 2. lambda:InvokeFunction ──▶ Lambda (입력 검증)
                                                     ├─ 3. sagemaker:InvokeEndpoint ─▶ SageMaker 실시간 Endpoint
                                                     ├─ 4. DynamoDB bike_predictions 저장
                                                     └─ 5. CloudWatch Logs 기록
```

- 배포 경로: A (SageMaker 관리형 ML 배포)
- Lambda를 앞에 두는 이유: 공통 API 계약(request_id, error 형식)과 입력 검증, DynamoDB 저장, 요청 로그를
  한 곳에서 처리하고, Endpoint는 예측만 맡기기 위해

## IAM 경계

| 주체 | 권한 | 범위 |
| --- | --- | --- |
| 나(배포하는 사용자) | `iam:PassRole` | SageMaker 실행 역할 1개 |
| API Gateway | `lambda:InvokeFunction` (Lambda 리소스 정책) | bikecast 함수 |
| Lambda 실행 역할 | `sagemaker:InvokeEndpoint` | `endpoint/bikecast-endpoint` |
| Lambda 실행 역할 | `dynamodb:PutItem`, `GetItem` | `bike_predictions` 테이블 |
| Lambda 실행 역할 | `logs:*LogGroup/Stream`, `PutLogEvents` | `/aws/lambda/bikecast*` |
| SageMaker 실행 역할 | `s3:GetObject`, `PutObject`, `ListBucket` | 프로젝트 버킷 |
| SageMaker 실행 역할 | ECR 이미지 pull, CloudWatch 로그·지표 | AWS 관리형 컨테이너, 학습·Endpoint 로그 |

정책 원문: `infra/lambda-policy.json`, `infra/sagemaker-role-policy.json`, `infra/sagemaker-trust-policy.json`

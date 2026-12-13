# 아키텍처

```
[학습]  S3 data/v1/SeoulBikeData.csv ──▶ SageMaker 학습 작업(scikit-learn 1.2-1 컨테이너, model/train.py)
                                              └─▶ S3 models/.../model.tar.gz (model.joblib + metrics.json)
                                                        └─▶ SageMaker 실시간 Endpoint (ml.m5.large)

[추론]  사용자 브라우저
          │ 0. S3 정적 웹사이트에서 입력 화면(web/index.html) 받기
          │ 1. POST /predict  또는  GET /predictions/{request_id}   (CORS 허용)
          ▼
        API Gateway (HTTP API) ── 2. lambda:InvokeFunction ──▶ Lambda bikecast-api
                                                                ├─ 3. 예측: 입력 검증 → sagemaker:InvokeEndpoint
                                                                ├─ 4. 예측 성공 시 DynamoDB bike_predictions 저장
                                                                │     조회: DynamoDB에서 request_id로 읽기
                                                                └─ 5. CloudWatch Logs에 요청별 한 줄 로그
```

- 배포 경로: A (SageMaker 관리형 ML 배포)
- Lambda를 앞에 두는 이유: 공통 API 계약(request_id, error 형식)과 입력 검증, DynamoDB 저장·조회, 요청 로그를
  한 곳에서 처리하고, Endpoint는 예측만 맡기기 위해
- 조회는 DynamoDB만 읽으므로 Endpoint가 꺼져 있어도 동작합니다. 예측은 Endpoint가 없으면 503을 돌려줍니다.
- 웹 화면을 S3 웹사이트로 올린 이유: PC 파일(`file://`)로 열면 브라우저가 출처(Origin)를 `null`로 보내고,
  API Gateway CORS가 이를 허용하지 않습니다. 웹 주소(`http://…s3-website…`)로 열면 허용됩니다.

## 자원 이름

| 자원 | 이름 |
| --- | --- |
| 모델·데이터 버킷 (비공개) | `bikecast-<계정>-ap-northeast-2` |
| 웹 화면 버킷 (읽기 공개) | `bikecast-web-<계정>-ap-northeast-2` |
| SageMaker Endpoint | `bikecast-endpoint` |
| Lambda 함수 | `bikecast-api` (Python 3.12) |
| API Gateway | `bikecast-api` (HTTP API) |
| DynamoDB 테이블 | `bike_predictions` (온디맨드, 키 `request_id`) |

## IAM 경계

| 주체 | 권한 | 범위 |
| --- | --- | --- |
| 나(배포하는 사용자) | `iam:PassRole` | SageMaker 실행 역할 1개 |
| API Gateway | `lambda:InvokeFunction` (Lambda 리소스 정책) | `bikecast-api` 함수, `POST /predict`와 `GET /predictions/*` 경로만 |
| Lambda 실행 역할 | `sagemaker:InvokeEndpoint` | `endpoint/bikecast-endpoint` |
| Lambda 실행 역할 | `dynamodb:PutItem`, `GetItem` | `bike_predictions` 테이블 |
| Lambda 실행 역할 | `logs:*LogGroup/Stream`, `PutLogEvents` | `/aws/lambda/bikecast*` |
| SageMaker 실행 역할 | `s3:GetObject`, `PutObject`, `ListBucket` | 모델·데이터 버킷 |
| SageMaker 실행 역할 | ECR 이미지 pull, CloudWatch 로그·지표 | AWS 관리형 컨테이너, 학습·Endpoint 로그 |
| 누구나 (웹 화면 버킷 정책) | `s3:GetObject` | 웹 화면 버킷의 객체만. ACL 공개는 계속 차단, 쓰기·목록 불가 |

## CORS (API Gateway)

| 항목 | 값 |
| --- | --- |
| AllowOrigins | `*` |
| AllowMethods | GET, POST, OPTIONS |
| AllowHeaders | content-type |

정책 원문: `infra/lambda-policy.json`, `infra/lambda-trust-policy.json`, `infra/sagemaker-role-policy.json`,
`infra/sagemaker-trust-policy.json`. 웹 버킷 정책은 `cloudshell/setup_web.sh`가 만듭니다.

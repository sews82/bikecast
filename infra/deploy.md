# 배포와 삭제 절차 (경로 A: SageMaker)

`<...>`는 본인 값으로 바꿉니다. 리전 예시는 `ap-northeast-2`(서울)입니다.
각 단계는 AWS 공식 문서와 대조해 확인한 뒤 실행하세요.

> **비용 주의:** SageMaker 실시간 Endpoint는 요청이 없어도 켜져 있는 동안 시간당 과금됩니다.
> 시험·시연할 때만 만들고, 끝나면 바로 7단계로 삭제하세요.

## 0. 권한·할당량 먼저 확인 (1주차)

- SageMaker 콘솔이 열리는지, 내 계정에 `iam:PassRole`(SageMaker 실행 역할을 넘겨줄 권한)이 있는지 확인
- Service Quotas → Amazon SageMaker에서 `ml.m5.large for training job usage`, `ml.m5.large for endpoint usage` 값이 1 이상인지 확인
- 막혀 있으면 화면을 캡처해 `docs/evidence/`에 저장하고 교수님과 대체 경로를 확정 (안내서 6.1절)

## 1. 로컬 시험

```bash
pip install scikit-learn pandas joblib pytest
pytest -q                                                    # 검증·핸들러·추론 함수 시험
python model/train.py --csv data/SeoulBikeData.csv          # 로컬 학습으로 MAE 미리 확인
```

## 2. S3 버킷과 SageMaker 실행 역할

```bash
aws s3 mb s3://<BUCKET_NAME>
aws s3api put-bucket-versioning --bucket <BUCKET_NAME> --versioning-configuration Status=Enabled

aws iam create-role --role-name bikecast-sagemaker-role \
  --assume-role-policy-document file://infra/sagemaker-trust-policy.json
aws iam put-role-policy --role-name bikecast-sagemaker-role --policy-name bikecast-sagemaker \
  --policy-document file://infra/sagemaker-role-policy.json
```

교육 계정에 이미 SageMaker 실행 역할(예: LabRole)이 주어져 있다면 그 ARN을 써도 됩니다.

## 3. 학습 작업 → 실시간 Endpoint 배포

```bash
pip install -r sagemaker/requirements.txt
python sagemaker/train_and_deploy.py \
  --bucket <BUCKET_NAME> \
  --role-arn arn:aws:iam::<ACCOUNT_ID>:role/bikecast-sagemaker-role \
  --csv data/SeoulBikeData.csv
```

- 학습 작업 로그, 모델 아티팩트 S3 URI, `model_version`, MAE가 출력되고 `model/metrics.json`에 저장됩니다.
- 학습만 먼저 해 보려면 `--skip-deploy`를 붙입니다(Endpoint 비용 없음).

Endpoint를 직접 호출해 확인:

```bash
python sagemaker/invoke_endpoint.py --endpoint-name bikecast-endpoint
```

## 4. DynamoDB 테이블

```bash
aws dynamodb create-table --table-name bike_predictions \
  --attribute-definitions AttributeName=request_id,AttributeType=S \
  --key-schema AttributeName=request_id,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST
```

## 5. Lambda 함수 (콘솔 기준)

1. 실행 역할 생성: 신뢰 주체 `lambda.amazonaws.com`, 정책은 `infra/lambda-policy.json`
2. `app/` 폴더 안의 `handler.py`, `validation.py`를 ZIP으로 묶기 (boto3는 런타임에 포함돼 있어 추가 설치 없음)
3. 함수 생성 → Python 3.12 → ZIP 업로드 → 핸들러 `handler.lambda_handler`
4. 환경변수: `ENDPOINT_NAME=bikecast-endpoint`, `TABLE_NAME=bike_predictions`
5. 제한 시간: 30초

## 6. API Gateway

1. REST API 또는 HTTP API 생성 → `/predict` `POST`
2. 통합: Lambda 프록시 → `bikecast` 함수 → 배포
3. 시험:

```bash
curl -s -X POST "<API_URL>/predict" -H "Content-Type: application/json" -d @tests/events/ok_body.json
curl -s -X POST "<API_URL>/predict" -H "Content-Type: application/json" -d @tests/events/bad_body.json
```

증거(캡처) → `docs/evidence/`: 학습 작업 상태·로그, 모델 S3 URI, 실행 역할 ARN, Endpoint `InService` 화면,
200·400 응답, DynamoDB 항목, CloudWatch 로그(`/aws/lambda/...`, `/aws/sagemaker/Endpoints/...`).

## 7. 삭제 (시연 직후 Endpoint부터)

```bash
python sagemaker/cleanup.py --endpoint-name bikecast-endpoint   # Endpoint → Endpoint Config → Model
```

프로젝트 종료 후 나머지:
1. API Gateway API, Lambda 함수 삭제
2. `aws dynamodb delete-table --table-name bike_predictions`
3. S3 객체(모든 버전)와 버킷 삭제
4. CloudWatch 로그 그룹(`/aws/lambda/bikecast*`, `/aws/sagemaker/*`), IAM 역할 삭제

SageMaker 콘솔 Endpoints 목록이 비어 있는 화면을 삭제 증거로 남깁니다.

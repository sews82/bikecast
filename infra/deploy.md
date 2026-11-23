# 배포와 삭제 절차

`<...>`는 본인 값으로 바꿉니다. 리전 예시는 `ap-northeast-2`(서울)입니다.
각 단계의 명령은 AWS 공식 문서와 대조해 확인한 뒤 실행하세요.

## 0. 로컬 시험 (배포 전)

```bash
docker build -f infra/Dockerfile -t bikecast:1.0.0 .
docker run --rm -p 9000:8080 \
  -v "$PWD/model/artifacts:/opt/model" \
  -e MODEL_LOCAL_PATH=/opt/model/model.joblib \
  bikecast:1.0.0

# 다른 터미널에서
curl -s -X POST "http://localhost:9000/2015-03-31/functions/function/invocations" \
  -d @tests/events/ok.json
```

## 1. S3에 데이터와 모델 업로드

```bash
aws s3 mb s3://<BUCKET_NAME>
aws s3api put-bucket-versioning --bucket <BUCKET_NAME> --versioning-configuration Status=Enabled
aws s3 cp data/SeoulBikeData.csv s3://<BUCKET_NAME>/data/v1/SeoulBikeData.csv
aws s3 cp model/artifacts/model.joblib s3://<BUCKET_NAME>/models/<MODEL_VERSION>/model.joblib
```

## 2. ECR에 이미지 push

```bash
aws ecr create-repository --repository-name bikecast
aws ecr get-login-password --region <REGION> | \
  docker login --username AWS --password-stdin <ACCOUNT_ID>.dkr.ecr.<REGION>.amazonaws.com
docker tag bikecast:1.0.0 <ACCOUNT_ID>.dkr.ecr.<REGION>.amazonaws.com/bikecast:1.0.0
docker push <ACCOUNT_ID>.dkr.ecr.<REGION>.amazonaws.com/bikecast:1.0.0
```

Apple Silicon(M1/M2 등) Mac이면 Lambda 아키텍처와 맞추기 위해 `docker build --platform linux/amd64 ...`로 빌드하거나, Lambda를 arm64로 만드세요.

## 3. DynamoDB 테이블

```bash
aws dynamodb create-table --table-name bike_predictions \
  --attribute-definitions AttributeName=request_id,AttributeType=S \
  --key-schema AttributeName=request_id,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST
```

## 4. Lambda 함수 (콘솔 기준)

1. 실행 역할 생성: 신뢰 주체 `lambda.amazonaws.com`, 정책은 `infra/iam-policy.json`
2. 함수 생성 → "컨테이너 이미지" → ECR의 `bikecast:1.0.0` 선택, 위 역할 연결
3. 구성: 메모리 1024MB, 제한 시간 30초(첫 호출에 모델을 불러오므로 기본 3초보다 길게)
4. 환경변수: `.env.example`의 `MODEL_S3_URI`, `MODEL_VERSION`, `TABLE_NAME`

## 5. API Gateway

1. REST API 또는 HTTP API 생성 → 리소스 `/predict`, 메서드 `POST`
2. 통합 유형: Lambda 프록시 통합 → `bikecast` 함수
3. 배포 후 받은 URL로 시험:

```bash
curl -s -X POST "<API_URL>/predict" -H "Content-Type: application/json" -d @tests/events/ok_body.json
curl -s -X POST "<API_URL>/predict" -H "Content-Type: application/json" -d @tests/events/bad_body.json
```

## 6. 확인할 증거 (docs/evidence/에 캡처 저장)

- 정상 200 응답, 오류 400 응답
- DynamoDB에서 같은 request_id 항목
- CloudWatch Logs에서 request_id 검색 결과
- ECR 이미지 태그, Lambda 구성 화면

## 7. 삭제 순서 (프로젝트 종료 후)

1. API Gateway API 삭제
2. Lambda 함수 삭제
3. ECR 리포지토리 삭제 (`aws ecr delete-repository --repository-name bikecast --force`)
4. DynamoDB 테이블 삭제 (`aws dynamodb delete-table --table-name bike_predictions`)
5. S3 객체(모든 버전)와 버킷 삭제
6. CloudWatch 로그 그룹 `/aws/lambda/bikecast`, IAM 역할 삭제

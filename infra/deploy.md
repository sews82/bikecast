# 배포와 삭제 절차 (경로 A: SageMaker, AWS CloudShell 기준)

모든 명령은 AWS 콘솔의 **CloudShell**(서울 리전 `ap-northeast-2`)에서 실행합니다.
스크립트가 만든 버킷·역할·API 주소는 `~/bikecast/.bikecast.env`에 기록되고, 다음 스크립트가 이어서 읽습니다.
스크립트는 여러 번 실행해도 됩니다(이미 있는 자원은 건너뛰거나 갱신).

> **비용 주의:** SageMaker 실시간 Endpoint는 요청이 없어도 켜져 있는 동안 시간당 과금됩니다.
> 시험·시연할 때만 만들고, 끝나면 바로 6단계로 삭제하세요.

## 0. 준비

1. 저장소를 ZIP으로 묶어 CloudShell에 업로드(작업 → 파일 업로드) → `unzip -o <파일> && cd bikecast`
2. 데이터 `data/SeoulBikeData.csv`를 함께 올립니다(Git에는 없음).
3. CloudShell은 세션이 새로 시작되면 `pip`로 설치한 패키지가 사라집니다. 그때는 다시 설치합니다.

```bash
pip3 install --no-cache-dir -q -r sagemaker/requirements.txt    # sagemaker>=2.200,<3
(cd ~ && python3 -c "import sagemaker; print(sagemaker.__version__)")
```

## 1. S3 버킷, SageMaker 실행 역할, 학습 작업

```bash
bash cloudshell/setup_and_train.sh
```

- 버킷 `bikecast-<계정>-<리전>`(버전 관리 켬), 역할 `bikecast-sagemaker-role`(`infra/sagemaker-*.json`)을 만들고
  학습 작업만 실행합니다(`--skip-deploy`, Endpoint 비용 없음).
- 결과: 모델 아티팩트 S3 URI, `model_version`, MAE → `model/metrics.json`

## 2. API: DynamoDB, Lambda, API Gateway

```bash
bash cloudshell/setup_api.sh
```

- DynamoDB `bike_predictions`(온디맨드), Lambda 실행 역할 `bikecast-lambda-role`(`infra/lambda-*.json`),
  Lambda `bikecast-api`(Python 3.12, `handler.lambda_handler`, 환경변수 `ENDPOINT_NAME`, `TABLE_NAME`),
  HTTP API `bikecast-api`의 `POST /predict`와 호출 권한을 만듭니다.

## 3. 조회 경로와 CORS

```bash
bash cloudshell/setup_ui.sh
```

- Lambda 코드 갱신, `GET /predictions/{request_id}` 경로와 호출 권한, CORS(GET·POST 허용)를 설정합니다.

## 4. 웹 화면 (S3 정적 웹사이트)

```bash
bash cloudshell/setup_web.sh
```

- 웹 전용 버킷 `bikecast-web-<계정>-<리전>`에 API 주소를 넣은 `index.html`을 올리고, 이 버킷만 읽기 공개합니다.
- 출력된 `http://…s3-website.<리전>.amazonaws.com` 주소로 엽니다. PC 파일(`file://`)로 열면 CORS에서 거부됩니다.

## 5. Endpoint 배포와 시험

```bash
source .bikecast.env
python3 sagemaker/deploy_endpoint.py --bucket "$BUCKET" --role-arn "$ROLE_ARN"   # 최신 model.tar.gz 배포, 약 8분
aws sagemaker describe-endpoint --endpoint-name bikecast-endpoint --query EndpointStatus --output text   # InService
bash cloudshell/test_api.sh
```

`test_api.sh`가 확인하는 것: 정상 요청 200(Endpoint 꺼져 있으면 503), 입력 오류 400, DynamoDB 저장,
조회 200, 없는 ID 404, CORS 사전 요청, CloudWatch 로그. 캡처는 `docs/evidence/`에 저장합니다.

## 6. 삭제 (시연 직후 Endpoint부터)

```bash
python3 sagemaker/cleanup.py                                   # Endpoint → Endpoint Config → Model
aws sagemaker list-endpoints --query "length(Endpoints)"       # 0이면 과금 중지
```

프로젝트 종료 후 나머지:

1. API Gateway `bikecast-api`, Lambda `bikecast-api` 삭제
2. `aws dynamodb delete-table --table-name bike_predictions`
3. 웹 버킷 삭제: `aws s3 rb "s3://$WEB_BUCKET" --force`
4. 모델·데이터 버킷의 객체(모든 버전)와 버킷 삭제
5. CloudWatch 로그 그룹(`/aws/lambda/bikecast*`, `/aws/sagemaker/*`), IAM 역할 2개 삭제

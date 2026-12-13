#!/usr/bin/env bash
# AWS CloudShell에서 실행: DynamoDB 테이블 -> Lambda 실행 역할 -> Lambda 함수 -> API Gateway(HTTP API) 연결
# 사용법: bash cloudshell/setup_api.sh   (여러 번 실행해도 이미 있는 자원은 건너뛰거나 코드만 갱신)
set -euo pipefail
cd "$(dirname "$0")/.."
source .bikecast.env

REGION="${REGION:-${AWS_REGION:-ap-northeast-2}}"
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
TABLE="bike_predictions"
FN="bikecast-api"
LAMBDA_ROLE="bikecast-lambda-role"
API_NAME="bikecast-api"
ENDPOINT_NAME="bikecast-endpoint"

# 1) DynamoDB 테이블 (온디맨드: 요청한 만큼만 과금)
if aws dynamodb describe-table --table-name "$TABLE" >/dev/null 2>&1; then
  echo "[1/5] DynamoDB 테이블이 이미 있습니다: $TABLE"
else
  aws dynamodb create-table --table-name "$TABLE" \
    --attribute-definitions AttributeName=request_id,AttributeType=S \
    --key-schema AttributeName=request_id,KeyType=HASH \
    --billing-mode PAY_PER_REQUEST >/dev/null
  aws dynamodb wait table-exists --table-name "$TABLE"
  echo "[1/5] DynamoDB 테이블 생성 완료: $TABLE"
fi

# 2) Lambda 실행 역할 (Endpoint 호출, 이 테이블 쓰기, 로그만 허용)
NEW_ROLE=0
if ! aws iam get-role --role-name "$LAMBDA_ROLE" >/dev/null 2>&1; then
  aws iam create-role --role-name "$LAMBDA_ROLE" \
    --assume-role-policy-document file://infra/lambda-trust-policy.json >/dev/null
  NEW_ROLE=1
fi
sed -e "s/<REGION>/${REGION}/g" -e "s/<ACCOUNT_ID>/${ACCOUNT_ID}/g" infra/lambda-policy.json > /tmp/bikecast-lambda-policy.json
aws iam put-role-policy --role-name "$LAMBDA_ROLE" --policy-name bikecast-lambda \
  --policy-document file:///tmp/bikecast-lambda-policy.json
LAMBDA_ROLE_ARN=$(aws iam get-role --role-name "$LAMBDA_ROLE" --query Role.Arn --output text)
echo "[2/5] Lambda 실행 역할 준비 완료: ${LAMBDA_ROLE_ARN}"
if [ "$NEW_ROLE" = 1 ]; then echo "      새 역할이 적용되도록 15초 기다립니다"; sleep 15; fi

# 3) Lambda 코드 묶기 (boto3는 Lambda 런타임에 들어 있어 handler.py, validation.py만 묶음)
rm -f /tmp/bikecast-api.zip
(cd app && python3 -m zipfile -c /tmp/bikecast-api.zip handler.py validation.py)

# 4) Lambda 함수 생성 또는 코드 갱신
if aws lambda get-function --function-name "$FN" >/dev/null 2>&1; then
  aws lambda update-function-code --function-name "$FN" --zip-file fileb:///tmp/bikecast-api.zip >/dev/null
  aws lambda wait function-updated-v2 --function-name "$FN"
  echo "[3/5] Lambda 코드 갱신 완료: $FN"
else
  created=0
  for i in 1 2 3 4 5 6; do
    if aws lambda create-function --function-name "$FN" --runtime python3.12 \
        --role "$LAMBDA_ROLE_ARN" --handler handler.lambda_handler \
        --zip-file fileb:///tmp/bikecast-api.zip --timeout 30 --memory-size 256 \
        --environment "Variables={ENDPOINT_NAME=${ENDPOINT_NAME},TABLE_NAME=${TABLE}}" >/dev/null 2>/tmp/lambda-create.err; then
      created=1; break
    fi
    echo "      역할 적용 대기 중... (${i}/6)"; sleep 10
  done
  if [ "$created" != 1 ]; then cat /tmp/lambda-create.err; exit 1; fi
  aws lambda wait function-active-v2 --function-name "$FN"
  echo "[3/5] Lambda 함수 생성 완료: $FN"
fi
FN_ARN=$(aws lambda get-function --function-name "$FN" --query Configuration.FunctionArn --output text)

# 5) API Gateway HTTP API (POST /predict -> Lambda), 없으면 생성
API_ID=$(aws apigatewayv2 get-apis --query "Items[?Name=='${API_NAME}'].ApiId | [0]" --output text)
if [ -z "$API_ID" ] || [ "$API_ID" = "None" ]; then
  API_ID=$(aws apigatewayv2 create-api --name "$API_NAME" --protocol-type HTTP \
    --target "$FN_ARN" --route-key "POST /predict" --query ApiId --output text)
  echo "[4/5] API Gateway 생성 완료: $API_ID"
else
  echo "[4/5] API Gateway가 이미 있습니다: $API_ID"
fi

# 6) API Gateway가 이 Lambda를 호출할 수 있게 허용 (리소스 기반 정책)
if aws lambda add-permission --function-name "$FN" --statement-id apigw-predict \
    --action lambda:InvokeFunction --principal apigateway.amazonaws.com \
    --source-arn "arn:aws:execute-api:${REGION}:${ACCOUNT_ID}:${API_ID}/*/*/predict" >/dev/null 2>&1; then
  echo "[5/5] 호출 권한 추가 완료"
else
  echo "[5/5] 호출 권한이 이미 있습니다"
fi

API_URL=$(aws apigatewayv2 get-api --api-id "$API_ID" --query ApiEndpoint --output text)
grep -v -e '^API_URL=' -e '^API_ID=' .bikecast.env > /tmp/env.tmp || true
printf 'API_ID=%s\nAPI_URL=%s\n' "$API_ID" "$API_URL" >> /tmp/env.tmp
mv /tmp/env.tmp .bikecast.env
echo ""
echo "완료! API 주소: ${API_URL}/predict"
echo "다음: bash cloudshell/test_api.sh"

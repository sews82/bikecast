#!/usr/bin/env bash
# AWS CloudShell에서 실행: 조회 API 추가 + 웹 화면용 CORS 설정
#   1) Lambda 코드 갱신 (GET /predictions/{request_id} 처리 추가)
#   2) API Gateway에 GET /predictions/{request_id} 경로 추가 (기존 Lambda 통합 재사용)
#   3) 그 경로로도 Lambda를 호출할 수 있게 호출 권한 추가
#   4) CORS 설정: 브라우저 화면(web/index.html)에서 API를 부를 수 있게 허용
# 사용법: bash cloudshell/setup_ui.sh   (setup_api.sh를 먼저 실행한 뒤, 여러 번 실행해도 됨)
set -euo pipefail
cd "$(dirname "$0")/.."
source .bikecast.env

REGION="${REGION:-${AWS_REGION:-ap-northeast-2}}"
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
FN="bikecast-api"
ROUTE_KEY='GET /predictions/{request_id}'

if [ -z "${API_ID:-}" ]; then
  echo "API_ID가 없습니다. 먼저 bash cloudshell/setup_api.sh 를 실행하세요."; exit 1
fi

# 1) Lambda 코드 갱신
rm -f /tmp/bikecast-api.zip
(cd app && python3 -m zipfile -c /tmp/bikecast-api.zip handler.py validation.py)
aws lambda update-function-code --function-name "$FN" --zip-file fileb:///tmp/bikecast-api.zip >/dev/null
aws lambda wait function-updated-v2 --function-name "$FN"
echo "[1/4] Lambda 코드 갱신 완료 (조회 기능 포함)"

# 2) 조회 경로 추가: POST /predict가 쓰는 Lambda 통합을 그대로 연결
INTEGRATION_ID=$(aws apigatewayv2 get-routes --api-id "$API_ID" \
  --query "Items[?RouteKey=='POST /predict'].Target | [0]" --output text | sed 's#integrations/##')
EXISTING=$(aws apigatewayv2 get-routes --api-id "$API_ID" \
  --query "Items[?RouteKey=='${ROUTE_KEY}'].RouteId | [0]" --output text)
if [ -z "$EXISTING" ] || [ "$EXISTING" = "None" ]; then
  aws apigatewayv2 create-route --api-id "$API_ID" --route-key "$ROUTE_KEY" \
    --target "integrations/${INTEGRATION_ID}" >/dev/null
  echo "[2/4] 경로 추가 완료: ${ROUTE_KEY}"
else
  echo "[2/4] 경로가 이미 있습니다: ${ROUTE_KEY}"
fi

# 3) 호출 권한 (이 경로에서 온 요청만 허용)
if aws lambda add-permission --function-name "$FN" --statement-id apigw-lookup \
    --action lambda:InvokeFunction --principal apigateway.amazonaws.com \
    --source-arn "arn:aws:execute-api:${REGION}:${ACCOUNT_ID}:${API_ID}/*/GET/predictions/*" >/dev/null 2>&1; then
  echo "[3/4] 조회 경로 호출 권한 추가 완료"
else
  echo "[3/4] 조회 경로 호출 권한이 이미 있습니다"
fi

# 4) CORS: 설정하면 API Gateway가 사전 요청(OPTIONS)에 자동으로 응답한다
aws apigatewayv2 update-api --api-id "$API_ID" --cors-configuration \
  '{"AllowOrigins":["*"],"AllowMethods":["GET","POST","OPTIONS"],"AllowHeaders":["content-type"],"MaxAge":300}' >/dev/null
echo "[4/4] CORS 설정 완료 (모든 출처에서 GET·POST 허용)"

echo ""
echo "완료! 웹 화면 'API 주소' 칸에 넣을 값:"
echo "  ${API_URL}"
echo "조회 시험: curl -s \"${API_URL}/predictions/req-0001\""

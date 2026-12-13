#!/usr/bin/env bash
# 배포된 API에 정상·오류 요청을 보내고, DynamoDB 저장과 CloudWatch 로그를 확인
# 사용법: bash cloudshell/test_api.sh
set -uo pipefail
cd "$(dirname "$0")/.."
source .bikecast.env

echo "API: ${API_URL}/predict"
echo "Endpoint 상태: $(aws sagemaker describe-endpoint --endpoint-name bikecast-endpoint --query EndpointStatus --output text 2>/dev/null || echo '없음(꺼져 있음)')"

for f in ok_body bad_body; do
  echo ""
  echo "== 요청: tests/events/${f}.json"
  curl -s -w "\n-> HTTP %{http_code}\n" -X POST "${API_URL}/predict" \
    -H "Content-Type: application/json" -d @"tests/events/${f}.json"
done

echo ""
echo "== DynamoDB 저장 확인 (request_id = req-0001)"
AWS_PAGER="" aws dynamodb get-item --table-name bike_predictions \
  --key '{"request_id":{"S":"req-0001"}}' --output json

echo ""
echo "== 조회 API: GET /predictions/req-0001 (저장된 기록이 있으면 200)"
curl -s -w "\n-> HTTP %{http_code}\n" "${API_URL}/predictions/req-0001"

echo ""
echo "== 조회 API: 없는 ID (404 기대)"
curl -s -w "\n-> HTTP %{http_code}\n" "${API_URL}/predictions/no-such-id"

echo ""
echo "== CORS 사전 요청 확인 (access-control-allow-origin 줄이 보이면 설정됨)"
curl -s -o /dev/null -D - -X OPTIONS "${API_URL}/predict" \
  -H "Origin: http://example.com" -H "Access-Control-Request-Method: POST" \
  -H "Access-Control-Request-Headers: content-type" | grep -i -e "^HTTP" -e "access-control" || true

echo ""
echo "== CloudWatch 로그 (최근 10분)"
aws logs tail /aws/lambda/bikecast-api --since 10m --format short 2>/dev/null | grep request_id | tail -n 8

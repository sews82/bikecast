#!/usr/bin/env bash
# AWS CloudShell에서 실행: 웹 화면(web/index.html)을 S3 정적 웹사이트로 배포
#
# 왜 필요한가: PC에서 파일(file://)로 열면 브라우저가 출처(Origin)를 "null"로 보내고,
# API Gateway CORS는 null 출처를 허용하지 않는다. 웹 주소(http://)로 열면 해결된다.
#
# 만드는 것: 화면 전용 버킷 bikecast-web-<계정>-<리전> (모델이 든 버킷과 분리)
#   - 이 버킷만 퍼블릭 읽기 허용 (객체 읽기 s3:GetObject만, 쓰기·목록은 불가)
#   - index.html 한 파일만 올림. API 주소를 넣어 올려서 화면에서 따로 입력할 필요 없음
# 사용법: bash cloudshell/setup_web.sh   (index.html을 고친 뒤 다시 실행하면 파일만 갱신)
# 삭제:   aws s3 rb "s3://<버킷>" --force
set -euo pipefail
cd "$(dirname "$0")/.."
source .bikecast.env

REGION="${REGION:-${AWS_REGION:-ap-northeast-2}}"
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
WEB_BUCKET="bikecast-web-${ACCOUNT_ID}-${REGION}"

if [ -z "${API_URL:-}" ]; then
  echo "API_URL이 없습니다. 먼저 bash cloudshell/setup_api.sh 를 실행하세요."; exit 1
fi

# 0) 계정 전체에 퍼블릭 정책 차단이 켜져 있으면 버킷 정책을 붙일 수 없으므로 먼저 확인
ACCT_BLOCK=$(aws s3control get-public-access-block --account-id "$ACCOUNT_ID" \
  --query "PublicAccessBlockConfiguration.BlockPublicPolicy" --output text 2>/dev/null || echo "None")
if [ "$ACCT_BLOCK" = "True" ]; then
  echo "계정 수준 '퍼블릭 액세스 차단'이 켜져 있어 웹사이트 버킷을 공개할 수 없습니다."
  echo "S3 콘솔 > 이 계정에 대한 퍼블릭 액세스 차단 설정을 확인한 뒤 다시 실행하세요."
  exit 1
fi

# 1) 버킷 만들기
if aws s3api head-bucket --bucket "$WEB_BUCKET" 2>/dev/null; then
  echo "[1/5] 버킷이 이미 있습니다: $WEB_BUCKET"
else
  aws s3api create-bucket --bucket "$WEB_BUCKET" --region "$REGION" \
    --create-bucket-configuration LocationConstraint="$REGION" >/dev/null
  echo "[1/5] 버킷 생성 완료: $WEB_BUCKET"
fi

# 2) 이 버킷만 '버킷 정책을 통한 공개'를 허용 (ACL을 통한 공개는 계속 차단)
aws s3api put-public-access-block --bucket "$WEB_BUCKET" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=false,RestrictPublicBuckets=false
echo "[2/5] 퍼블릭 액세스 차단 조정 완료 (정책 공개만 허용)"

# 3) 정적 웹사이트 호스팅 켜기
aws s3api put-bucket-website --bucket "$WEB_BUCKET" \
  --website-configuration '{"IndexDocument":{"Suffix":"index.html"}}'
echo "[3/5] 정적 웹사이트 호스팅 설정 완료"

# 4) 누구나 객체를 '읽기'만 할 수 있게 하는 버킷 정책
cat > /tmp/bikecast-web-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [{
    "Sid": "PublicReadWebPage",
    "Effect": "Allow",
    "Principal": "*",
    "Action": "s3:GetObject",
    "Resource": "arn:aws:s3:::${WEB_BUCKET}/*"
  }]
}
EOF
aws s3api put-bucket-policy --bucket "$WEB_BUCKET" --policy file:///tmp/bikecast-web-policy.json
echo "[4/5] 읽기 전용 버킷 정책 적용 완료"

# 5) API 주소를 넣은 index.html 올리기
sed "s#const DEFAULT_API = \"\";#const DEFAULT_API = \"${API_URL}\";#" web/index.html > /tmp/bikecast-index.html
grep -q "const DEFAULT_API = \"${API_URL}\";" /tmp/bikecast-index.html || { echo "API 주소를 넣지 못했습니다"; exit 1; }
aws s3 cp /tmp/bikecast-index.html "s3://${WEB_BUCKET}/index.html" \
  --content-type "text/html; charset=utf-8" --cache-control "no-cache" >/dev/null
echo "[5/5] index.html 업로드 완료"

WEB_URL="http://${WEB_BUCKET}.s3-website.${REGION}.amazonaws.com"
grep -v -e '^WEB_BUCKET=' -e '^WEB_URL=' .bikecast.env > /tmp/env.tmp || true
printf 'WEB_BUCKET=%s\nWEB_URL=%s\n' "$WEB_BUCKET" "$WEB_URL" >> /tmp/env.tmp
mv /tmp/env.tmp .bikecast.env

echo ""
echo "완료! 웹 화면 주소: ${WEB_URL}"
echo "CORS 확인:"
curl -s -o /dev/null -D - -X OPTIONS "${API_URL}/predict" \
  -H "Origin: ${WEB_URL}" -H "Access-Control-Request-Method: POST" \
  -H "Access-Control-Request-Headers: content-type" | grep -i -e "^HTTP" -e "access-control-allow-origin" || true

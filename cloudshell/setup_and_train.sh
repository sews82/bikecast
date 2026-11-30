#!/usr/bin/env bash
# AWS CloudShell에서 실행: S3 버킷·SageMaker 실행 역할 준비 -> SageMaker 학습 작업 (Endpoint는 만들지 않음)
# 사용법: bash cloudshell/setup_and_train.sh
set -euo pipefail
cd "$(dirname "$0")/.."

REGION="${AWS_REGION:-ap-northeast-2}"
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
BUCKET="bikecast-${ACCOUNT_ID}-${REGION}"
ROLE_NAME="bikecast-sagemaker-role"
echo "리전: ${REGION} / 버킷: ${BUCKET} / 역할: ${ROLE_NAME}"

# 1) S3 버킷 (이미 있으면 건너뜀) + 버전 관리
if aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  echo "[1/4] 버킷이 이미 있습니다"
else
  aws s3api create-bucket --bucket "$BUCKET" --region "$REGION" \
    --create-bucket-configuration LocationConstraint="$REGION" >/dev/null
  echo "[1/4] 버킷 생성 완료"
fi
aws s3api put-bucket-versioning --bucket "$BUCKET" --versioning-configuration Status=Enabled

# 2) SageMaker 실행 역할 (이미 있으면 정책만 갱신)
NEW_ROLE=0
if ! aws iam get-role --role-name "$ROLE_NAME" >/dev/null 2>&1; then
  aws iam create-role --role-name "$ROLE_NAME" \
    --assume-role-policy-document file://infra/sagemaker-trust-policy.json >/dev/null
  NEW_ROLE=1
fi
sed "s/<BUCKET_NAME>/${BUCKET}/g" infra/sagemaker-role-policy.json > /tmp/bikecast-sagemaker-policy.json
aws iam put-role-policy --role-name "$ROLE_NAME" --policy-name bikecast-sagemaker \
  --policy-document file:///tmp/bikecast-sagemaker-policy.json
ROLE_ARN=$(aws iam get-role --role-name "$ROLE_NAME" --query Role.Arn --output text)
echo "[2/4] 실행 역할 준비 완료: ${ROLE_ARN}"
if [ "$NEW_ROLE" = 1 ]; then echo "      새 역할이 적용되도록 20초 기다립니다"; sleep 20; fi

# 3) SageMaker Python SDK v2 설치 (이미 있으면 건너뜀)
if python3 -c "import sagemaker, sys; sys.exit(0 if sagemaker.__version__.startswith('2.') else 1)" 2>/dev/null; then
  echo "[3/4] SageMaker SDK가 이미 설치돼 있습니다"
else
  echo "[3/4] SageMaker SDK 설치 중 (몇 분 걸릴 수 있음)"
  pip3 install --user --no-cache-dir -q -r sagemaker/requirements.txt
fi

# 다음 단계에서 다시 쓰도록 값 저장
printf 'BUCKET=%s\nROLE_ARN=%s\nREGION=%s\n' "$BUCKET" "$ROLE_ARN" "$REGION" > .bikecast.env

# 4) 학습 작업 실행 (--skip-deploy: Endpoint 없음 = Endpoint 비용 없음)
echo "[4/4] SageMaker 학습 작업 시작"
python3 sagemaker/train_and_deploy.py --bucket "$BUCKET" --role-arn "$ROLE_ARN" \
  --csv data/SeoulBikeData.csv --skip-deploy
echo "완료: 위의 학습 작업 이름, 모델 아티팩트 S3 URI, model_version, MAE를 캡처해 두세요."

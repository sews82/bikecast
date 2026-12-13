"""이미 학습된 모델 아티팩트로 실시간 Endpoint만 배포 (학습을 다시 하지 않음)

사용 예:
  python3 sagemaker/deploy_endpoint.py --bucket <버킷> --role-arn <SageMaker 실행 역할 ARN>
  --model-data 를 생략하면 버킷 models/ 아래에서 가장 최근의 output/model.tar.gz 를 사용합니다.

주의: Endpoint는 켜져 있는 동안 시간당 과금됩니다. 시험이 끝나면 sagemaker/cleanup.py로 삭제하세요.
"""
import argparse
from pathlib import Path

import boto3
import sagemaker
from sagemaker.sklearn.model import SKLearnModel

ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK_VERSION = "1.2-1"


def latest_model_data(bucket):
    s3 = boto3.client("s3")
    newest = None
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix="models/"):
        for obj in page.get("Contents", []):
            if obj["Key"].endswith("output/model.tar.gz"):
                if newest is None or obj["LastModified"] > newest["LastModified"]:
                    newest = obj
    if newest is None:
        raise SystemExit("버킷 models/ 아래에 학습된 model.tar.gz가 없습니다. 먼저 학습을 실행하세요.")
    return "s3://{}/{}".format(bucket, newest["Key"])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--bucket", required=True)
    p.add_argument("--role-arn", required=True)
    p.add_argument("--model-data", help="s3://.../output/model.tar.gz (생략하면 가장 최근 것)")
    p.add_argument("--endpoint-name", default="bikecast-endpoint")
    p.add_argument("--instance", default="ml.m5.large")
    args = p.parse_args()

    model_data = args.model_data or latest_model_data(args.bucket)
    print("배포할 모델:", model_data)

    session = sagemaker.Session(default_bucket=args.bucket)
    model = SKLearnModel(
        model_data=model_data,
        role=args.role_arn,
        entry_point="train.py",
        source_dir=str(ROOT / "model"),
        framework_version=FRAMEWORK_VERSION,
        py_version="py3",
        sagemaker_session=session,
    )
    model.deploy(initial_instance_count=1, instance_type=args.instance, endpoint_name=args.endpoint_name)
    print("Endpoint 배포 완료:", args.endpoint_name)
    print("시험: bash cloudshell/test_api.sh   /   삭제: python3 sagemaker/cleanup.py")


if __name__ == "__main__":
    main()

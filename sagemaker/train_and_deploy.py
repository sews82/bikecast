"""SageMaker 학습 작업 실행 -> 실시간 Endpoint 배포

사전 준비: pip install -r sagemaker/requirements.txt, AWS 자격 증명 설정(aws configure 또는 SageMaker Studio)
사용 예:
  python sagemaker/train_and_deploy.py \
      --bucket <버킷> --role-arn arn:aws:iam::<계정>:role/<SageMaker 실행 역할> \
      --csv data/SeoulBikeData.csv

주의: Endpoint는 켜져 있는 동안 시간당 과금됩니다. 시연이 끝나면 sagemaker/cleanup.py로 반드시 삭제하세요.
"""
import argparse
import json
import tarfile
import tempfile
from pathlib import Path

import boto3
import sagemaker
from sagemaker.sklearn.estimator import SKLearn

ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK_VERSION = "1.2-1"  # SageMaker Scikit-learn 컨테이너 버전 (scikit-learn 1.2.1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--bucket", required=True)
    p.add_argument("--role-arn", required=True, help="SageMaker 실행 역할 ARN")
    p.add_argument("--csv", default=str(ROOT / "data" / "SeoulBikeData.csv"))
    p.add_argument("--dataset-prefix", default="data/v1")
    p.add_argument("--train-instance", default="ml.m5.large")
    p.add_argument("--endpoint-instance", default="ml.m5.large")
    p.add_argument("--endpoint-name", default="bikecast-endpoint")
    p.add_argument("--skip-deploy", action="store_true", help="학습만 하고 배포는 하지 않음")
    args = p.parse_args()

    session = sagemaker.Session(default_bucket=args.bucket)

    # 1) 학습 데이터를 S3에 업로드 (dataset_version = seoulbike-v1)
    train_uri = session.upload_data(args.csv, bucket=args.bucket, key_prefix=args.dataset_prefix)
    print("학습 데이터:", train_uri)

    # 2) 학습 작업 실행: model/train.py 가 SageMaker 관리형 scikit-learn 컨테이너에서 실행됨
    estimator = SKLearn(
        entry_point="train.py",
        source_dir=str(ROOT / "model"),
        framework_version=FRAMEWORK_VERSION,
        py_version="py3",
        instance_type=args.train_instance,
        instance_count=1,
        role=args.role_arn,
        sagemaker_session=session,
        output_path="s3://{}/models".format(args.bucket),
        base_job_name="bikecast-train",
    )
    estimator.fit({"train": "s3://{}/{}".format(args.bucket, args.dataset_prefix)})
    model_data = estimator.model_data
    print("학습 작업:", estimator.latest_training_job.name)
    print("모델 아티팩트:", model_data)

    # 3) 모델 아티팩트에서 metrics.json 을 꺼내 저장 (model_version, MAE 기록용)
    metrics = read_metrics(model_data)
    (ROOT / "model" / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(metrics, indent=2, ensure_ascii=False))

    if args.skip_deploy:
        return

    # 4) 실시간 Endpoint 배포 (Model -> Endpoint Configuration -> Endpoint 가 함께 만들어짐)
    estimator.deploy(
        initial_instance_count=1,
        instance_type=args.endpoint_instance,
        endpoint_name=args.endpoint_name,
    )
    print("Endpoint 배포 완료:", args.endpoint_name)
    print("다음: python sagemaker/invoke_endpoint.py --endpoint-name", args.endpoint_name)


def read_metrics(model_data_uri):
    bucket, key = model_data_uri.replace("s3://", "", 1).split("/", 1)
    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / "model.tar.gz"
        boto3.client("s3").download_file(bucket, key, str(local))
        with tarfile.open(local) as tar:
            # 압축 안의 경로가 "metrics.json" 또는 "./metrics.json" 일 수 있어 파일명으로 찾는다
            member = next(m for m in tar.getmembers() if Path(m.name).name == "metrics.json")
            return json.load(tar.extractfile(member))


if __name__ == "__main__":
    main()

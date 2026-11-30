"""SageMaker 과금 자원 삭제: Endpoint -> Endpoint Configuration -> Model

사용 예: python sagemaker/cleanup.py --endpoint-name bikecast-endpoint
삭제 후 SageMaker 콘솔의 Inference > Endpoints 화면을 캡처해 docs/evidence/ 에 남기세요.
"""
import argparse

import boto3
from botocore.exceptions import ClientError


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--endpoint-name", default="bikecast-endpoint")
    args = p.parse_args()

    sm = boto3.client("sagemaker")
    try:
        desc = sm.describe_endpoint(EndpointName=args.endpoint_name)
    except ClientError as e:
        print("Endpoint를 찾지 못했습니다(이미 삭제됐을 수 있음):", e)
        return

    config_name = desc["EndpointConfigName"]
    config = sm.describe_endpoint_config(EndpointConfigName=config_name)
    model_names = [v["ModelName"] for v in config["ProductionVariants"]]

    sm.delete_endpoint(EndpointName=args.endpoint_name)
    print("삭제: Endpoint", args.endpoint_name)
    sm.delete_endpoint_config(EndpointConfigName=config_name)
    print("삭제: Endpoint Configuration", config_name)
    for name in model_names:
        sm.delete_model(ModelName=name)
        print("삭제: Model", name)


if __name__ == "__main__":
    main()

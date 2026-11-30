"""배포된 SageMaker Endpoint를 직접 호출해 보는 시험 (sagemaker-runtime InvokeEndpoint)

사용 예: python sagemaker/invoke_endpoint.py --endpoint-name bikecast-endpoint
"""
import argparse
import json

import boto3

SAMPLE = {"hour": 8, "temperature_c": 12.0, "humidity_pct": 70, "wind_mps": 1.5,
          "rainfall_mm": 2.0, "snowfall_cm": 0, "season": "Autumn", "holiday": False}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--endpoint-name", default="bikecast-endpoint")
    args = p.parse_args()

    runtime = boto3.client("sagemaker-runtime")
    res = runtime.invoke_endpoint(
        EndpointName=args.endpoint_name,
        ContentType="application/json",
        Accept="application/json",
        Body=json.dumps({"instances": [SAMPLE]}),
    )
    print(json.loads(res["Body"].read()))


if __name__ == "__main__":
    main()

# model/

| 파일 | 내용 |
| --- | --- |
| `train.py` | 학습·평가·버전 생성 + SageMaker 추론 함수(`model_fn`, `input_fn`, `predict_fn`, `output_fn`) |
| `metrics.json` | SageMaker 학습 결과(model_version, MAE 등). `sagemaker/train_and_deploy.py`가 생성 (Git에 올림) |
| `artifacts/` | 로컬 실험 결과 (Git에 올리지 않음) |

## 실행 환경

- SageMaker 학습·추론: AWS 관리형 Scikit-learn 컨테이너 `1.2-1` (scikit-learn 1.2.1)
- 같은 컨테이너에서 학습하고 추론하므로 scikit-learn 버전이 자동으로 일치합니다.
- `train.py`는 컨테이너의 Python 3.8에서도 돌도록 작성했습니다.

## 모델 버전 규칙

`model_version = rf-<학습일 YYYYMMDD>-<model.joblib sha256 앞 12자리>`

- Endpoint 응답에 model_version이 함께 오므로, 어떤 모델 파일이 결과를 냈는지 요청 로그로 증명할 수 있습니다.
- 데이터 버전: `seoulbike-v1` (S3 `data/v1/`)

| model_version | 학습 작업 이름 | 모델 S3 URI | Git commit | MAE | 기준선 MAE |
| --- | --- | --- | --- | --- | --- |
| rf-20261130-1f665e9112bb | bikecast-train-2026-11-30-12-33-53-092 | s3://bikecast-525666469086-ap-northeast-2/models/bikecast-train-2026-11-30-12-33-53-092/output/model.tar.gz | 0fafc46 (학습 코드) | 146.63 | 410.41 |

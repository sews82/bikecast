# model/

| 파일 | 내용 |
| --- | --- |
| `train.py` | 학습, 평가(MAE·RMSE·기준선 MAE), 모델 저장, 버전 생성 |
| `artifacts/model.joblib` | 학습된 모델 (Git에 올리지 않음, S3에 업로드) |
| `artifacts/metrics.json` | 평가 결과와 버전 정보 (Git에 올림) |

## 모델 버전 규칙

`model_version = rf-<학습일 YYYYMMDD>-<model.joblib sha256 앞 12자리>`

- 같은 파일이면 해시가 같으므로, 응답의 model_version으로 어떤 파일이 쓰였는지 증명할 수 있습니다.
- 데이터 버전: `seoulbike-v1` (S3 `data/v1/`)
- 학습 코드 버전: 학습할 때의 Git commit을 아래 표에 기록합니다.

| model_version | 데이터 | Git commit | MAE | 기준선 MAE | 비고 |
| --- | --- | --- | --- | --- | --- |
| (학습 후 기록) | seoulbike-v1 | | | | |

## 주의

Lambda 이미지의 scikit-learn 버전은 학습할 때의 버전과 같아야 합니다.
`python -c "import sklearn; print(sklearn.__version__)"`로 확인한 값을 `infra/requirements.txt`에 고정하세요.

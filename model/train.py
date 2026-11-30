"""모델 학습 + SageMaker 추론 진입점 (SageMaker Scikit-learn 컨테이너 1.2-1, Python 3.8과 호환되게 작성)

하나의 파일이 두 역할을 합니다.
1) 학습: SageMaker 학습 작업이 `python train.py`로 실행 -> /opt/ml/model 에 model.joblib, metrics.json 저장
   로컬 실험: python model/train.py --csv data/SeoulBikeData.csv --model-dir model/artifacts
2) 추론: SageMaker Endpoint가 이 파일의 model_fn / input_fn / predict_fn / output_fn 을 호출
"""
import argparse
import glob
import hashlib
import json
import os
from datetime import date

import joblib
import numpy as np
import pandas as pd

DATASET_VERSION = "seoulbike-v1"
NUMERIC = ["hour", "temperature_c", "humidity_pct", "wind_mps", "rainfall_mm", "snowfall_cm"]
FEATURES = NUMERIC + ["season", "holiday"]

# API 필드명 -> 원본 컬럼을 찾을 때 쓰는 키워드 (원본 컬럼명은 단위 표기가 섞여 있어 키워드로 찾는다)
COLUMN_KEYWORDS = {
    "target": ["rented bike count"],
    "hour": ["hour"],
    "temperature_c": ["temperature"],
    "humidity_pct": ["humidity"],
    "wind_mps": ["wind"],
    "rainfall_mm": ["rainfall"],
    "snowfall_cm": ["snowfall"],
    "season": ["season"],
    "holiday": ["holiday"],
    "functioning_day": ["functioning"],
}


# ---------------------------------------------------------------- 학습

def read_csv(path):
    # 원본 CSV에는 '°' 같은 문자가 있어 utf-8로 안 읽히면 cp1252로 다시 읽는다
    try:
        return pd.read_csv(path)
    except UnicodeDecodeError:
        return pd.read_csv(path, encoding="cp1252")


def find_columns(df):
    mapping = {}
    for name, keys in COLUMN_KEYWORDS.items():
        hits = [c for c in df.columns if any(k in c.lower() for k in keys)
                and not (name == "temperature_c" and "dew" in c.lower())]
        if not hits:
            raise SystemExit("'{}'에 해당하는 컬럼을 찾지 못했습니다. 실제 컬럼: {}".format(name, list(df.columns)))
        mapping[name] = hits[0]
    return mapping


def prepare(df):
    cols = find_columns(df)
    print("컬럼 매핑:", json.dumps(cols, ensure_ascii=False))
    # 운영하지 않은 날(대여 0건)은 예측 대상이 아니므로 뺀다
    df = df[df[cols["functioning_day"]].astype(str).str.lower() == "yes"]
    X = pd.DataFrame({k: df[cols[k]] for k in NUMERIC + ["season"]})
    X["holiday"] = df[cols["holiday"]].astype(str).str.lower().eq("holiday")
    y = df[cols["target"]].astype(float)
    return X, y


def build_pipeline():
    from sklearn.compose import ColumnTransformer
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder

    pre = ColumnTransformer([
        ("season", OneHotEncoder(handle_unknown="ignore"), ["season"]),
        ("rest", "passthrough", NUMERIC + ["holiday"]),
    ])
    model = RandomForestRegressor(n_estimators=200, random_state=42, n_jobs=-1)
    return Pipeline([("pre", pre), ("model", model)])


def train(csv_path, model_dir):
    from sklearn.metrics import mean_absolute_error, mean_squared_error
    from sklearn.model_selection import train_test_split

    X, y = prepare(read_csv(csv_path))
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=42)

    # 기준선: 시간대별 평균 대여 수
    hourly_mean = y_tr.groupby(X_tr["hour"]).mean()
    base_pred = X_te["hour"].map(hourly_mean).fillna(y_tr.mean())

    pipe = build_pipeline().fit(X_tr, y_tr)
    pred = pipe.predict(X_te)

    os.makedirs(model_dir, exist_ok=True)
    model_path = os.path.join(model_dir, "model.joblib")
    joblib.dump(pipe, model_path)
    with open(model_path, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()

    import sklearn
    metrics = {
        "model_version": "rf-{:%Y%m%d}-{}".format(date.today(), sha[:12]),
        "dataset_version": DATASET_VERSION,
        "sklearn_version": sklearn.__version__,
        "sha256": sha,
        "rows_train": int(len(X_tr)),
        "rows_test": int(len(X_te)),
        "mae": round(float(mean_absolute_error(y_te, pred)), 2),
        "rmse": round(float(np.sqrt(mean_squared_error(y_te, pred))), 2),
        "baseline_mae": round(float(mean_absolute_error(y_te, base_pred)), 2),
    }
    with open(os.path.join(model_dir, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2, ensure_ascii=False)
    # SageMaker 학습 작업에서는 이 출력이 CloudWatch 로그(/aws/sagemaker/TrainingJobs)에 남는다
    print(json.dumps(metrics, ensure_ascii=False))
    print("성공 기준(MAE < 기준선 MAE):", "통과" if metrics["mae"] < metrics["baseline_mae"] else "미달")
    return metrics


# ---------------------------------------------------------------- SageMaker 추론 함수

def model_fn(model_dir):
    """Endpoint가 시작될 때 한 번 호출된다."""
    with open(os.path.join(model_dir, "metrics.json"), encoding="utf-8") as f:
        version = json.load(f)["model_version"]
    return {"pipeline": joblib.load(os.path.join(model_dir, "model.joblib")), "model_version": version}


def input_fn(request_body, request_content_type):
    """요청 본문: {"instances": [{hour, temperature_c, ..., season, holiday}, ...]}"""
    if request_content_type != "application/json":
        raise ValueError("지원하지 않는 Content-Type: {}".format(request_content_type))
    if isinstance(request_body, (bytes, bytearray)):
        request_body = request_body.decode("utf-8")
    rows = json.loads(request_body)["instances"]
    return pd.DataFrame(rows, columns=FEATURES)


def predict_fn(input_data, model):
    preds = model["pipeline"].predict(input_data)
    return {"predictions": [max(0, int(round(float(p)))) for p in preds],
            "model_version": model["model_version"]}


def output_fn(prediction, accept):
    return json.dumps(prediction), "application/json"


# ---------------------------------------------------------------- 실행

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    # SageMaker 학습 작업은 SM_MODEL_DIR, SM_CHANNEL_TRAIN 환경변수를 넣어 준다
    parser.add_argument("--model-dir", default=os.environ.get("SM_MODEL_DIR", "model/artifacts"))
    parser.add_argument("--train-dir", default=os.environ.get("SM_CHANNEL_TRAIN"))
    parser.add_argument("--csv", help="로컬 실험용 CSV 경로")
    args = parser.parse_args()

    csv_path = args.csv
    if csv_path is None and args.train_dir:
        found = sorted(glob.glob(os.path.join(args.train_dir, "*.csv")))
        if not found:
            raise SystemExit("학습 채널 {}에 CSV가 없습니다".format(args.train_dir))
        csv_path = found[0]
    if csv_path is None:
        raise SystemExit("--csv 경로를 주거나 SageMaker 학습 작업에서 실행하세요")
    train(csv_path, args.model_dir)

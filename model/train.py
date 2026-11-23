"""모델 학습: 데이터 -> 학습/평가 -> model.joblib + metrics.json

사용법
  python model/train.py --csv data/SeoulBikeData.csv   # 내려받은 CSV 사용
  python model/train.py                                # ucimlrepo로 직접 내려받기 (인터넷 필요)
"""
import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

DATASET_VERSION = "seoulbike-v1"
OUT_DIR = Path(__file__).parent / "artifacts"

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
NUMERIC = ["hour", "temperature_c", "humidity_pct", "wind_mps", "rainfall_mm", "snowfall_cm"]


def load_raw(csv_path):
    if csv_path:
        # 원본 CSV에는 '°' 같은 문자가 있어 utf-8로 안 읽히면 cp1252로 다시 읽는다
        try:
            return pd.read_csv(csv_path)
        except UnicodeDecodeError:
            return pd.read_csv(csv_path, encoding="cp1252")
    from ucimlrepo import fetch_ucirepo

    ds = fetch_ucirepo(id=560)
    parts = [ds.data.features]
    if ds.data.targets is not None:
        parts.append(ds.data.targets)
    return pd.concat(parts, axis=1)


def find_columns(df):
    mapping = {}
    for name, keys in COLUMN_KEYWORDS.items():
        hits = [c for c in df.columns if any(k in c.lower() for k in keys)
                and not (name == "temperature_c" and "dew" in c.lower())]
        if not hits:
            raise SystemExit(f"'{name}'에 해당하는 컬럼을 찾지 못했습니다. 실제 컬럼: {list(df.columns)}")
        mapping[name] = hits[0]
    return mapping


def prepare(df):
    cols = find_columns(df)
    print("컬럼 매핑:", json.dumps(cols, ensure_ascii=False, indent=2))
    # 운영하지 않은 날(대여 0건)은 예측 대상이 아니므로 뺀다
    df = df[df[cols["functioning_day"]].astype(str).str.lower() == "yes"]
    X = pd.DataFrame({k: df[cols[k]] for k in NUMERIC + ["season"]})
    X["holiday"] = df[cols["holiday"]].astype(str).str.lower().eq("holiday")
    y = df[cols["target"]].astype(float)
    return X, y


def build_pipeline():
    pre = ColumnTransformer([
        ("season", OneHotEncoder(handle_unknown="ignore"), ["season"]),
        ("rest", "passthrough", NUMERIC + ["holiday"]),
    ])
    model = RandomForestRegressor(n_estimators=200, random_state=42, n_jobs=-1)
    return Pipeline([("pre", pre), ("model", model)])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", help="SeoulBikeData.csv 경로")
    args = parser.parse_args()

    X, y = prepare(load_raw(args.csv))
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=42)

    # 기준선: 시간대별 평균 대여 수
    hourly_mean = y_tr.groupby(X_tr["hour"]).mean()
    base_pred = X_te["hour"].map(hourly_mean).fillna(y_tr.mean())

    pipe = build_pipeline().fit(X_tr, y_tr)
    pred = pipe.predict(X_te)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    model_path = OUT_DIR / "model.joblib"
    joblib.dump(pipe, model_path)
    sha = hashlib.sha256(model_path.read_bytes()).hexdigest()
    model_version = f"rf-{date.today():%Y%m%d}-{sha[:12]}"

    metrics = {
        "model_version": model_version,
        "dataset_version": DATASET_VERSION,
        "sha256": sha,
        "rows_train": len(X_tr),
        "rows_test": len(X_te),
        "mae": round(float(mean_absolute_error(y_te, pred)), 2),
        "rmse": round(float(np.sqrt(mean_squared_error(y_te, pred))), 2),
        "baseline_mae": round(float(mean_absolute_error(y_te, base_pred)), 2),
    }
    (OUT_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False))
    print(json.dumps(metrics, indent=2, ensure_ascii=False))
    print("성공 기준(MAE < 기준선 MAE):", "통과" if metrics["mae"] < metrics["baseline_mae"] else "미달")


if __name__ == "__main__":
    main()

# BikeCast — 서울 자전거 대여 수요 예측 API

시간과 날씨 조건을 보내면 서울 공공자전거의 시간당 예상 대여 건수를 돌려주는 AI 서비스입니다.
모델은 **Amazon SageMaker** 학습 작업으로 학습하고 실시간 Endpoint로 배포하며,
API Gateway + Lambda가 입력 검증·저장·조회·로그를 맡고, S3 정적 웹사이트가 입력 화면을 제공합니다.

- 팀원: 김세진 (AI응용학과 2493024) — 1인 수행 (데이터 / AI 및 API / 클라우드 및 운영)
- 배포 경로: **A (SageMaker 관리형 ML 배포)**
- 데이터: [UCI Seoul Bike Sharing Demand](https://archive.ics.uci.edu/dataset/560/seoul+bike+sharing+demand) (2017-12 ~ 2018-11, 시간 단위)

```
사용자(브라우저) → S3 정적 웹사이트(입력 화면)
        │  POST /predict, GET /predictions/{request_id}   (CORS 허용)
        ▼
   API Gateway (HTTP API) → Lambda(검증·저장·조회·로그) → SageMaker 실시간 Endpoint(scikit-learn 모델)
                              ├→ DynamoDB bike_predictions        ↑ 모델 아티팩트(S3) ← SageMaker 학습 작업
                              └→ CloudWatch Logs
```

자세한 구성과 IAM 권한: `docs/architecture.md`

**웹 화면:** http://bikecast-web-525666469086-ap-northeast-2.s3-website.ap-northeast-2.amazonaws.com
(비용 때문에 평소에는 SageMaker Endpoint를 꺼 두어 예측은 503 안내가 나오고, 저장된 기록 조회는 됩니다.
예: 요청 ID `req-0001`. 예측 시연은 백업 영상과 `docs/evidence` 참고)

## 결과 요약

| 항목 | 결과 |
| --- | --- |
| AI 품질 (시험 데이터 1,693시간) | MAE **146.63대**, RMSE 245.68 — 기준선(시간대별 평균) MAE 410.41보다 오차 64% 감소 |
| 모델 버전 | `rf-…-1f665e9112bb` (11/30, 12/7 재학습에서 같은 해시로 재현) |
| 정상 요청 | 200, 예: 여름 18시 25℃ → 3,180대 / 겨울 8시 -2℃ → 584대 |
| 오류 처리 | 400 입력 오류, 404 없는 기록, 503 Endpoint 꺼짐 |
| 저장·조회 | 성공한 예측을 DynamoDB에 저장, 요청 ID로 조회 (Endpoint가 꺼져도 조회 가능) |
| 응답 시간 (Lambda 측정) | 첫 요청 2,869 ms, 바로 이은 요청 68 ms |
| 시험 코드 | 19개 통과 (`pytest -q`) |

실행 증빙 캡처: `docs/evidence/` · API 명세: `docs/api.md` · 비용: `docs/cost.md`

## 저장소 구조

| 폴더 또는 파일 | 내용 |
| --- | --- |
| `README.md` | 프로젝트 소개, 결과, 실행 방법, 배포 경로, 팀원 역할 |
| `app/` | Lambda 핸들러(`handler.py`: 예측 = 검증 → Endpoint 호출 → 저장, 조회 = DynamoDB 읽기)와 입력 검증 |
| `model/` | `train.py`: 학습 코드 + SageMaker 추론 함수(model_fn 등), 모델 버전 기록 |
| `sagemaker/` | 학습 작업·Endpoint 배포(`train_and_deploy.py`, `deploy_endpoint.py`), 호출 시험, 자원 삭제(`cleanup.py`) |
| `cloudshell/` | AWS CloudShell에서 실행하는 설치 스크립트: 학습, API, 조회·CORS, 웹 화면, 시험 |
| `web/` | 입력·조회 웹 화면(`index.html`, S3 정적 웹사이트로 배포) |
| `infra/` | IAM 정책(Lambda, SageMaker 실행 역할), 배포·삭제 절차(`deploy.md`) |
| `tests/` | 검증·핸들러·조회·추론 함수 시험과 예시 요청 |
| `docs/` | API 명세, 아키텍처·IAM 표, 비용, 실행 증빙 |
| `.env.example` | 필요한 환경변수 이름과 예시 (실제 값 제외) |

## 로컬 실행

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1   /  Mac·Linux: source .venv/bin/activate
pip install scikit-learn pandas joblib pytest

pytest -q                                              # 시험 19개
python model/train.py --csv data/SeoulBikeData.csv    # 로컬 학습(MAE 미리 확인)
```

## 배포와 삭제 (AWS CloudShell)

`infra/deploy.md`를 순서대로 따릅니다. 요약:

```bash
bash cloudshell/setup_and_train.sh     # S3 버킷, SageMaker 실행 역할, 학습 작업
bash cloudshell/setup_api.sh           # DynamoDB, Lambda, API Gateway (POST /predict)
bash cloudshell/setup_ui.sh            # 조회 경로 GET /predictions/{request_id}, CORS
bash cloudshell/setup_web.sh           # 웹 화면을 S3 정적 웹사이트로 배포
source .bikecast.env && python3 sagemaker/deploy_endpoint.py --bucket "$BUCKET" --role-arn "$ROLE_ARN"
bash cloudshell/test_api.sh            # 200·400·조회 200·404·CORS·로그 확인
python3 sagemaker/cleanup.py           # 시연 직후 Endpoint 삭제
```

**Endpoint는 켜져 있는 동안 과금되므로 시연 후 바로 `cleanup.py`로 삭제합니다.**

## API

`docs/api.md` 참고. 요청 예시: `tests/events/ok_body.json`

| 경로 | 설명 |
| --- | --- |
| `POST /predict` | 8개 조건으로 예측, 결과 저장 |
| `GET /predictions/{request_id}` | 저장된 예측 기록 조회 |

## 한계와 개선 방향

- 비 온 시간이 전체의 약 6%(516시간)라, 드문 조건(예: 가을 8시 비 2mm, 16℃ → 397대)에서는 예측이 직관과 다를 수 있음
- 요일(주말) 정보가 없고 2017~2018년 데이터라 현재 이용량과 차이가 있을 수 있음
- API는 인증 없이 공개되어 있음 → API 키·사용량 제한 추가 필요

## 변경 기록

| 날짜 | 변경 | 이유 |
| --- | --- | --- |
| 2026-11-23 | 저장소 생성 (경로 C: Lambda) | |
| 2026-11-24 | 배포 경로를 A(SageMaker)로 변경 | 관리형 ML 학습·배포 경험, 안내서 기본 경로 |
| 2026-11-30 | SageMaker 학습 작업 완료 (MAE 146.63) | |
| 2026-12-07 | Endpoint 배포·호출·삭제, API Gateway + Lambda + DynamoDB 연결 | 정상·오류 요청 시연 |
| 2026-12-07 | 조회 API, CORS, 웹 화면 추가 | 안내서의 "저장·조회", "사용자 인터페이스" 항목 |
| 2026-12-14 | 웹 화면을 S3 정적 웹사이트로 배포, 최종 시연·증빙 | PC 파일(file://)로 연 화면은 출처가 null이라 CORS에서 거부됨 |

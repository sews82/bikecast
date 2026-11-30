# BikeCast — 서울 자전거 대여 수요 예측 API

시간과 날씨 조건을 보내면 서울 공공자전거의 시간당 예상 대여 건수를 돌려주는 AI API입니다.
모델은 **Amazon SageMaker** 학습 작업으로 학습하고 실시간 Endpoint로 배포하며,
API Gateway + Lambda가 입력 검증·저장·로그를 맡고 Endpoint를 호출합니다.

- 팀원: [이름] ([학번]) — 1인 수행 (데이터 / AI 및 API / 클라우드 및 운영)
- 배포 경로: **A (SageMaker 관리형 ML 배포)**
- 데이터: [UCI Seoul Bike Sharing Demand](https://archive.ics.uci.edu/dataset/560/seoul+bike+sharing+demand)

```
사용자 → API Gateway → Lambda(검증·저장·로그) → SageMaker 실시간 Endpoint(scikit-learn 모델)
                         ├→ DynamoDB              ↑ 모델 아티팩트(S3) ← SageMaker 학습 작업
                         └→ CloudWatch Logs
```

## 저장소 구조

| 폴더 또는 파일 | 내용 |
| --- | --- |
| `README.md` | 프로젝트 소개, 실행 방법, 배포 경로, 팀원 역할 |
| `app/` | Lambda 핸들러(`handler.py`: 검증 → Endpoint 호출 → 저장 → 응답)와 입력 검증 |
| `model/` | `train.py`: 학습 코드 + SageMaker 추론 함수(model_fn 등), 모델 버전 설명 |
| `sagemaker/` | 학습 작업·Endpoint 배포, Endpoint 호출 시험, 자원 삭제 스크립트 |
| `infra/` | IAM 정책(Lambda, SageMaker 실행 역할), 배포·삭제 절차 |
| `tests/` | 검증·핸들러·추론 함수 시험과 예시 요청 |
| `docs/` | API 명세, 아키텍처·IAM 표, 비용 추정, 실행 증거 |
| `.env.example` | 필요한 환경변수 이름과 예시 (실제 값 제외) |

## 로컬 실행

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1   /  Mac·Linux: source .venv/bin/activate
pip install scikit-learn pandas joblib pytest

pytest -q                                              # 시험 14개
python model/train.py --csv data/SeoulBikeData.csv    # 로컬 학습(MAE 미리 확인)
```

## 배포와 삭제

`infra/deploy.md`를 순서대로 따릅니다. **Endpoint는 켜져 있는 동안 과금되므로 시연 후 바로
`python sagemaker/cleanup.py`로 삭제합니다.**

## API

`docs/api.md` 참고. 요청 예시: `tests/events/ok_body.json`

## 변경 기록

| 날짜 | 변경 | 이유 |
| --- | --- | --- |
| 2026-11-23 | 저장소 생성 (경로 C: Lambda) | |
| 2026-11-24 | 배포 경로를 A(SageMaker)로 변경 | 관리형 ML 학습·배포 경험, 안내서 기본 경로 |

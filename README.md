# BikeCast — 서울 자전거 대여 수요 예측 API

시간과 날씨 조건을 보내면 서울 공공자전거의 시간당 예상 대여 건수를 돌려주는 AI API입니다.
AWS API Gateway + Lambda(컨테이너 이미지)로 배포합니다.

- 팀원: [이름] ([학번]) — 1인 수행 (데이터 / AI 및 API / 클라우드 및 운영)
- 배포 경로: C (API Gateway + Lambda)
- 데이터: [UCI Seoul Bike Sharing Demand](https://archive.ics.uci.edu/dataset/560/seoul+bike+sharing+demand)

## 저장소 구조

| 폴더 또는 파일 | 내용 |
| --- | --- |
| `README.md` | 프로젝트 소개, 실행 방법, 배포 경로, 팀원 역할 |
| `app/` | Lambda 핸들러(`handler.py`)와 입력 검증(`validation.py`) |
| `model/` | 학습 코드(`train.py`), 평가 결과, 모델 버전 설명 |
| `infra/` | Dockerfile, requirements, IAM 정책, 배포·삭제 절차 |
| `tests/` | 정상·오류 요청 시험과 예시 이벤트 |
| `docs/` | API 명세, 아키텍처·IAM 표, 비용 추정, 실행 증거 |
| `.env.example` | 필요한 환경변수 이름과 예시 (실제 값 제외) |

## 로컬 실행

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install scikit-learn pandas joblib pytest ucimlrepo

# 1) 모델 학습 (CSV를 내려받았다면 --csv data/SeoulBikeData.csv)
python model/train.py

# 2) 시험
pytest -q
```

## 배포와 삭제

`infra/deploy.md`를 순서대로 따릅니다.

## API

`docs/api.md` 참고. 요청 예시: `tests/events/ok_body.json`

## 변경 기록

| 날짜 | 변경 | 이유 |
| --- | --- | --- |
| 2026-11-23 | 저장소 생성 | |

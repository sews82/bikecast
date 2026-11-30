# 비용 추정

SageMaker 실시간 Endpoint는 **켜져 있는 시간**만큼 과금되므로, 비용의 대부분은 Endpoint 가동 시간이 결정합니다.
그래서 "필요할 때만 켜고 바로 삭제"하는 운영 규칙을 함께 적습니다.

## 가정

| 항목 | 가정 |
| --- | --- |
| 학습 작업 | ml.m5.large 1대, 1회당 약 10분 이하 × 5회 |
| 실시간 Endpoint | ml.m5.large 1대, 시험·리허설·발표 합계 20시간 |
| Lambda | 월 1,000회 호출, 메모리 256MB, 평균 1초 |
| API Gateway | 월 1,000 요청 |
| DynamoDB | 온디맨드, 월 1,000 쓰기 |
| S3 | 1GB 미만 |
| 리전 | ap-northeast-2 (서울) |

## 계산

[AWS Pricing Calculator](https://calculator.aws/)에 위 가정을 넣어 아래 표를 채웁니다. 계산일도 적습니다.

| 서비스 | 월 예상 비용 (USD) | 근거 |
| --- | --- | --- |
| SageMaker 학습 | | 인스턴스 시간 × 단가 |
| SageMaker Endpoint | | 가동 시간 × 단가 |
| Lambda | | |
| API Gateway | | |
| DynamoDB | | |
| S3 | | |
| 합계 | | 계산일: |

**참고 비교:** 같은 Endpoint를 한 달 내내(약 730시간) 켜 두면 얼마인지도 계산해, 가동 시간 관리가 왜 중요한지 보여 줍니다.

## 실제 사용량 비교

종료 시 Billing 콘솔의 실제 금액과 Endpoint 가동 기록(생성·삭제 시각)을 적어 가정과 비교합니다.

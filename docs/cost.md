# 비용 추정

## 가정

| 항목 | 가정 |
| --- | --- |
| 호출 수 | 월 1,000회 (개발·시험·데모 합계) |
| Lambda | 메모리 1,024MB, 평균 실행 1초 |
| API Gateway | 월 1,000 요청 |
| DynamoDB | 온디맨드, 월 1,000 쓰기 |
| S3 | 저장 1GB 미만 |
| ECR | 이미지 1개 (크기는 빌드 후 기록) |
| 리전 | ap-northeast-2 (서울) |

## 계산

[AWS Pricing Calculator](https://calculator.aws/)에 위 가정을 넣어 서비스별 금액을 아래 표에 기록합니다.
계산한 날짜도 함께 적습니다(요금은 바뀔 수 있음).

| 서비스 | 월 예상 비용 (USD) | 근거 |
| --- | --- | --- |
| Lambda | | |
| API Gateway | | |
| DynamoDB | | |
| S3 | | |
| ECR | | |
| 합계 | | 계산일: |

## 실제 사용량 비교

프로젝트 종료 시 Billing 콘솔의 실제 금액과 CloudWatch의 실제 호출 수를 적어 가정과 비교합니다.

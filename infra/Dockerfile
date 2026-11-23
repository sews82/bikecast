# 빌드: 저장소 최상위 폴더에서 실행
#   docker build -f infra/Dockerfile -t bikecast:1.0.0 .
FROM public.ecr.aws/lambda/python:3.12

COPY infra/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt --target "${LAMBDA_TASK_ROOT}"

COPY app/ ${LAMBDA_TASK_ROOT}/

# 파일명.함수명
CMD ["handler.lambda_handler"]

# Lambda container image for the FastAPI backend.
# Build on an Apple-silicon Mac with:  docker build --platform linux/amd64 -t bank-desk-api .
# Keep it x86_64 (amd64): the pinned database driver has no arm64 build for this base image.
FROM public.ecr.aws/lambda/python:3.11

COPY requirements.txt ${LAMBDA_TASK_ROOT}/
RUN pip install --no-cache-dir -r ${LAMBDA_TASK_ROOT}/requirements.txt

COPY app ${LAMBDA_TASK_ROOT}/app
COPY data ${LAMBDA_TASK_ROOT}/data
COPY lambda_handler.py ${LAMBDA_TASK_ROOT}/

CMD ["lambda_handler.handler"]

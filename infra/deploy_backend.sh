#!/usr/bin/env bash
# AWS STEP: builds the backend container, pushes it to ECR and updates the Lambda.
# Needs Docker Desktop running and `aws configure` done. See infra/aws-runbook.md, step 7.
#
#   bash infra/deploy_backend.sh                 # first time: creates the ECR repo, prints the image URI
#   bash infra/deploy_backend.sh --update        # later: pushes a new image and updates the Lambda
set -euo pipefail

REGION=ap-south-1
REPO=bank-desk-api
FUNCTION=bank-desk-api

ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
REGISTRY="$ACCOUNT.dkr.ecr.$REGION.amazonaws.com"
IMAGE="$REGISTRY/$REPO:latest"

aws ecr describe-repositories --repository-names "$REPO" --region "$REGION" >/dev/null 2>&1 \
  || aws ecr create-repository --repository-name "$REPO" --region "$REGION" >/dev/null

aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "$REGISTRY"

cd "$(dirname "$0")/../backend"
# Lambda runs x86_64 by default; --provenance=false keeps the image in a format Lambda accepts.
docker buildx build --platform linux/amd64 --provenance=false -t "$IMAGE" --push .

if [ "${1:-}" = "--update" ]; then
  aws lambda update-function-code --function-name "$FUNCTION" --image-uri "$IMAGE" --region "$REGION" >/dev/null
  aws lambda wait function-updated --function-name "$FUNCTION" --region "$REGION"
  echo "Lambda $FUNCTION now runs $IMAGE"
else
  echo "Pushed $IMAGE"
  echo "Next: create the Lambda function from this image (runbook step 7)."
fi

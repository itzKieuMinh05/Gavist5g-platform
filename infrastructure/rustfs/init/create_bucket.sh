#!/bin/sh
set -eu

RUSTFS_ENDPOINT="${RUSTFS_ENDPOINT:-http://rustfs:9000}"
AWS_ACCESS_KEY_ID="${RUSTFS_ACCESS_KEY:?RUSTFS_ACCESS_KEY is required}"
AWS_SECRET_ACCESS_KEY="${RUSTFS_SECRET_KEY:?RUSTFS_SECRET_KEY is required}"
AWS_DEFAULT_REGION="${RUSTFS_REGION:-us-east-1}"
BUCKET_NAME="${RUSTFS_BUCKET:-gavist5g}"

export AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_DEFAULT_REGION
if ! aws --endpoint-url "${RUSTFS_ENDPOINT}" s3api head-bucket --bucket "${BUCKET_NAME}" >/dev/null 2>&1; then
  aws --endpoint-url "${RUSTFS_ENDPOINT}" s3 mb "s3://${BUCKET_NAME}" --region "${AWS_DEFAULT_REGION}"
fi
aws --endpoint-url "${RUSTFS_ENDPOINT}" s3 ls

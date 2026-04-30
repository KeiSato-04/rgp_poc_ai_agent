"""
Manual Metadata Lambda

S3 manuals/ プレフィックスにドキュメントが PUT されたとき、
Bedrock Knowledge Base 用の `<key>.metadata.json` を自動生成する。

なぜ必要か:
  Bedrock KB のメタデータフィルタ (category=manual) を効かせるには、
  各ドキュメントと同じパスに `<filename>.metadata.json` が必要。
  PDF を S3 に置いただけでは作られないので、本 Lambda で自動付与する。

トリガー:
  s3:ObjectCreated:* on s3://<DOCUMENTS_BUCKET>/manuals/*
  ※ .metadata.json 自身は除外（ループ防止）。

動作:
  1. metadata.json が既に存在すれば何もしない
  2. 無ければ {"metadataAttributes":{"category":"manual"}} を作って PUT
  3. 念のため manuals データソースの ingestion job を明示的に start
     （kb_sync 側でも走るが、メタデータ書き込み前に走るレースを回避するため）
"""
import json
import logging
import os
import urllib.parse

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client("s3")
bedrock_agent = boto3.client(
    "bedrock-agent",
    region_name=os.environ.get("AWS_DEFAULT_REGION", "ap-northeast-1"),
)

KNOWLEDGE_BASE_ID = os.environ["KNOWLEDGE_BASE_ID"]
MANUAL_DATA_SOURCE_ID = os.environ["MANUAL_DATA_SOURCE_ID"]

METADATA_SUFFIX = ".metadata.json"
DEFAULT_METADATA = {"metadataAttributes": {"category": "manual"}}


def lambda_handler(event, context):
    logger.info(f"Received event: {json.dumps(event)}")

    wrote_any = False
    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])

        if key.endswith(METADATA_SUFFIX):
            logger.info(f"Skip metadata file itself: {key}")
            continue
        if not key.startswith("manuals/"):
            logger.info(f"Skip non-manuals key: {key}")
            continue
        if key.endswith("/"):
            # フォルダ作成イベント
            continue

        meta_key = key + METADATA_SUFFIX
        if _exists(bucket, meta_key):
            logger.info(f"Metadata already exists: {meta_key}")
            continue

        try:
            s3.put_object(
                Bucket=bucket,
                Key=meta_key,
                Body=json.dumps(DEFAULT_METADATA, ensure_ascii=False).encode("utf-8"),
                ContentType="application/json",
            )
            logger.info(f"Wrote metadata: s3://{bucket}/{meta_key}")
            wrote_any = True
        except ClientError as e:
            logger.error(f"Failed to put metadata {meta_key}: {e}")

    if wrote_any:
        _start_ingestion()

    return {"statusCode": 200, "body": json.dumps({"wroteMetadata": wrote_any})}


def _exists(bucket, key) -> bool:
    try:
        s3.head_object(Bucket=bucket, Key=key)
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
            return False
        raise


def _start_ingestion():
    """manuals データソースを再同期。既に走っていれば ConflictException を握りつぶす"""
    try:
        resp = bedrock_agent.start_ingestion_job(
            knowledgeBaseId=KNOWLEDGE_BASE_ID,
            dataSourceId=MANUAL_DATA_SOURCE_ID,
            description="Auto-ingest after metadata generation",
        )
        logger.info(f"Started ingestion job: {resp['ingestionJob']['ingestionJobId']}")
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code in ("ConflictException", "ThrottlingException"):
            logger.info(f"Ingestion already running, skip: {code}")
        else:
            logger.error(f"start_ingestion_job failed: {e}")

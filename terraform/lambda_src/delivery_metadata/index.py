"""
Delivery Metadata Lambda

S3 DeliveryNote/ プレフィックスにファイルが PUT されたとき、
Bedrock Knowledge Base 用の `<key>.metadata.json` を自動生成する。

トリガー:
  s3:ObjectCreated:* on s3://<DOCUMENTS_BUCKET>/DeliveryNote/*
  ※ .metadata.json 自身は除外（ループ防止）。

動作:
  1. .metadata.json が既にあれば skip
  2. ファイル名から型番・都道府県を推測してメタデータ作成
     - manual/manual_<MODEL>.{pdf|json} → documentType=product_manual, modelNumber=<MODEL>
     - delivery_<NN>.{pdf|json}        → documentType=delivery_note
       （詳細メタデータ prefecture/company は同名の sidecar (生成スクリプト側) があれば優先）
  3. すべて category=orders を付与
  4. delivery_notes データソースの ingestion job を起動
"""
import json
import logging
import os
import re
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
DELIVERY_DATA_SOURCE_ID = os.environ["DELIVERY_DATA_SOURCE_ID"]

METADATA_SUFFIX = ".metadata.json"
PREFIX = "DeliveryNote/"
MANUAL_RE = re.compile(r"manual_([A-Za-z0-9\-]+)\.(pdf|json)$")
DELIVERY_RE = re.compile(r"delivery_(\d+)\.(pdf|json)$")


def lambda_handler(event, context):
    logger.info(f"Received event: {json.dumps(event)}")

    wrote_any = False
    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])

        if key.endswith(METADATA_SUFFIX):
            logger.info(f"Skip metadata file itself: {key}")
            continue
        if not key.startswith(PREFIX):
            logger.info(f"Skip non-DeliveryNote key: {key}")
            continue
        if key.endswith("/"):
            continue

        meta_key = key + METADATA_SUFFIX
        if _exists(bucket, meta_key):
            logger.info(f"Metadata already exists: {meta_key}")
            continue

        attrs = _build_attributes(bucket, key)
        try:
            s3.put_object(
                Bucket=bucket,
                Key=meta_key,
                Body=json.dumps({"metadataAttributes": attrs}, ensure_ascii=False).encode("utf-8"),
                ContentType="application/json",
            )
            logger.info(f"Wrote metadata: s3://{bucket}/{meta_key} attrs={attrs}")
            wrote_any = True
        except ClientError as e:
            logger.error(f"Failed to put metadata {meta_key}: {e}")

    if wrote_any:
        _start_ingestion()

    return {"statusCode": 200, "body": json.dumps({"wroteMetadata": wrote_any})}


def _build_attributes(bucket: str, key: str) -> dict:
    """ファイル名と本文から KB 用属性を組み立てる。

    delivery_NN.pdf / .json は本文 (JSON) があれば prefecture / company_name / model_number を読み取る。
    無ければ最低限のメタデータのみ。
    """
    attrs = {"category": "orders"}
    fname = key.split("/")[-1]
    m = MANUAL_RE.search(fname)
    if m:
        attrs["documentType"] = "product_manual"
        attrs["modelNumber"] = m.group(1)
        return attrs
    m = DELIVERY_RE.search(fname)
    if m:
        attrs["documentType"] = "delivery_note"
        attrs["deliveryIndex"] = m.group(1)
        # 同階層に delivery_NN.json があれば中身から prefecture/company/models を取得
        json_key = key.rsplit(".", 1)[0] + ".json" if not key.endswith(".json") else key
        body = _try_get_json(bucket, json_key)
        if body:
            if body.get("prefecture"):
                attrs["prefecture"] = body["prefecture"]
            if body.get("company_name"):
                attrs["company"] = body["company_name"]
            if body.get("delivery_date"):
                attrs["deliveryDate"] = body["delivery_date"]
            models = [i.get("model_number") for i in body.get("items", []) if i.get("model_number")]
            if models:
                attrs["models"] = models
        return attrs
    return attrs


def _try_get_json(bucket: str, key: str):
    try:
        obj = s3.get_object(Bucket=bucket, Key=key)
        return json.loads(obj["Body"].read().decode("utf-8"))
    except ClientError as e:
        if e.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
            return None
        logger.warning(f"get_object {key} failed: {e}")
        return None
    except Exception as e:
        logger.warning(f"parse {key} failed: {e}")
        return None


def _exists(bucket, key) -> bool:
    try:
        s3.head_object(Bucket=bucket, Key=key)
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
            return False
        raise


def _start_ingestion():
    try:
        resp = bedrock_agent.start_ingestion_job(
            knowledgeBaseId=KNOWLEDGE_BASE_ID,
            dataSourceId=DELIVERY_DATA_SOURCE_ID,
            description="Auto-ingest after delivery metadata generation",
        )
        logger.info(f"Started ingestion job: {resp['ingestionJob']['ingestionJobId']}")
    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code in ("ConflictException", "ThrottlingException"):
            logger.info(f"Ingestion already running, skip: {code}")
        else:
            logger.error(f"start_ingestion_job failed: {e}")

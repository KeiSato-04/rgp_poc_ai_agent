"""
KB Sync Lambda
S3 の ObjectCreated/ObjectRemoved イベントで Knowledge Base の再同期を実行する。
S3 プレフィックスに応じて対応するデータソースを選択する:
  manuals/   → MANUAL_DATA_SOURCE_ID (社内マニュアル)
  personnel/ → PERSONNEL_DATA_SOURCE_ID (人材プロファイル)
"""
import json
import os
import logging
import urllib.parse

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

bedrock_agent = boto3.client("bedrock-agent", region_name=os.environ.get("AWS_DEFAULT_REGION", "ap-northeast-1"))

KNOWLEDGE_BASE_ID = os.environ["KNOWLEDGE_BASE_ID"]
MANUAL_DATA_SOURCE_ID = os.environ["MANUAL_DATA_SOURCE_ID"]
PERSONNEL_DATA_SOURCE_ID = os.environ["PERSONNEL_DATA_SOURCE_ID"]

# メタデータファイルはKB同期不要（本体ドキュメントと一緒に取り込まれる）
SKIP_SUFFIXES = (".metadata.json",)


def lambda_handler(event, context):
    """S3 イベントを受け取り対応する KB データソースを同期"""
    logger.info(f"Received event: {json.dumps(event)}")

    # 同期が必要なデータソースを収集
    data_sources_to_sync = set()
    changed_files = []

    for record in event.get("Records", []):
        event_name = record.get("eventName", "")
        bucket = record["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])

        # メタデータファイルはスキップ
        if any(key.endswith(sfx) for sfx in SKIP_SUFFIXES):
            logger.info(f"Skipping metadata file: {key}")
            continue

        logger.info(f"S3 event: {event_name}, bucket: {bucket}, key: {key}")
        changed_files.append({"event": event_name, "bucket": bucket, "key": key})

        # プレフィックスでデータソースを判定
        if key.startswith("manuals/"):
            data_sources_to_sync.add(("MANUAL", MANUAL_DATA_SOURCE_ID))
        elif key.startswith("personnel/"):
            data_sources_to_sync.add(("PERSONNEL", PERSONNEL_DATA_SOURCE_ID))
        else:
            logger.warning(f"Unknown prefix for key: {key}, skipping KB sync")

    if not changed_files and not data_sources_to_sync:
        logger.info("No files require KB sync")
        return {"statusCode": 200, "body": "No files to process"}

    # 各データソースを同期
    jobs_started = []
    for (ds_name, ds_id) in data_sources_to_sync:
        if _is_ingestion_running(ds_id):
            logger.info(f"{ds_name} ingestion already running, skipping")
            continue

        try:
            relevant_keys = [f["key"] for f in changed_files if (
                (ds_name == "MANUAL" and f["key"].startswith("manuals/")) or
                (ds_name == "PERSONNEL" and f["key"].startswith("personnel/"))
            )]
            description = f"Auto-sync [{ds_name}]: {', '.join(relevant_keys[:3])}"

            response = bedrock_agent.start_ingestion_job(
                knowledgeBaseId=KNOWLEDGE_BASE_ID,
                dataSourceId=ds_id,
                description=description[:2048],
            )
            job = response["ingestionJob"]
            logger.info(f"Started {ds_name} ingestion job: {job['ingestionJobId']}")
            jobs_started.append({
                "dataSource": ds_name,
                "dataSourceId": ds_id,
                "jobId": job["ingestionJobId"],
                "status": job["status"],
            })
        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            if error_code in ("ConflictException", "ThrottlingException"):
                logger.warning(f"{ds_name} KB sync skipped: {e}")
            else:
                logger.error(f"Failed to sync {ds_name}: {e}")

    return {
        "statusCode": 200,
        "body": json.dumps({
            "message": "KB 同期処理完了",
            "jobsStarted": jobs_started,
            "changedFiles": changed_files,
        }, ensure_ascii=False)
    }


def _is_ingestion_running(data_source_id: str) -> bool:
    """指定データソースで実行中のジョブがあるか確認"""
    try:
        response = bedrock_agent.list_ingestion_jobs(
            knowledgeBaseId=KNOWLEDGE_BASE_ID,
            dataSourceId=data_source_id,
            filters=[{"attribute": "STATUS", "operator": "EQ", "values": ["IN_PROGRESS", "STARTING"]}],
            maxResults=1,
        )
        return len(response.get("ingestionJobSummaries", [])) > 0
    except ClientError as e:
        logger.warning(f"Could not check ingestion status: {e}")
        return False



def lambda_handler(event, context):
    """S3 イベントを受け取り KB 同期を実行"""
    logger.info(f"Received event: {json.dumps(event)}")

    changed_files = []
    for record in event.get("Records", []):
        event_name = record.get("eventName", "")
        bucket = record.get("s3", {}).get("bucket", {}).get("name", "")
        key = record.get("s3", {}).get("object", {}).get("key", "")

        # URL デコード
        import urllib.parse
        key = urllib.parse.unquote_plus(key)

        logger.info(f"S3 event: {event_name}, bucket: {bucket}, key: {key}")
        changed_files.append({"event": event_name, "bucket": bucket, "key": key})

    if not changed_files:
        logger.info("No valid S3 records found")
        return {"statusCode": 200, "body": "No files to process"}

    # 実行中のジョブを確認 (重複防止)
    if _is_ingestion_running():
        logger.info("Ingestion job already running, skipping")
        return {
            "statusCode": 200,
            "body": json.dumps({
                "message": "Ingestion already running",
                "changedFiles": changed_files,
            })
        }

    # KB 同期ジョブを開始
    try:
        description = f"Auto-sync triggered by S3 change: {', '.join([f['key'] for f in changed_files[:3]])}"
        response = bedrock_agent.start_ingestion_job(
            knowledgeBaseId=KNOWLEDGE_BASE_ID,
            dataSourceId=DATA_SOURCE_ID,
            description=description[:2048],
        )

        job = response["ingestionJob"]
        job_id = job["ingestionJobId"]
        logger.info(f"Started KB ingestion job: {job_id}")

        return {
            "statusCode": 200,
            "body": json.dumps({
                "message": "KB 同期ジョブを開始しました",
                "ingestionJobId": job_id,
                "status": job["status"],
                "changedFiles": changed_files,
            })
        }

    except ClientError as e:
        error_code = e.response["Error"]["Code"]

        if error_code == "ConflictException":
            logger.warning("Ingestion job conflict - already running")
            return {
                "statusCode": 200,
                "body": json.dumps({"message": "同期ジョブは既に実行中です"})
            }

        if error_code == "ThrottlingException":
            logger.warning(f"Throttling exception: {e}")
            # Lambda の再試行に任せる
            raise

        logger.error(f"Failed to start ingestion job: {e}")
        raise


def _is_ingestion_running():
    """実行中の同期ジョブがあるか確認"""
    try:
        response = bedrock_agent.list_ingestion_jobs(
            knowledgeBaseId=KNOWLEDGE_BASE_ID,
            dataSourceId=DATA_SOURCE_ID,
            filters=[{
                "attribute": "STATUS",
                "operator": "EQ",
                "values": ["IN_PROGRESS", "STARTING"],
            }],
            maxResults=1,
        )
        jobs = response.get("ingestionJobSummaries", [])
        if jobs:
            logger.info(f"Found running job: {jobs[0]['ingestionJobId']}")
            return True
        return False
    except ClientError as e:
        logger.error(f"Error checking ingestion jobs: {e}")
        return False

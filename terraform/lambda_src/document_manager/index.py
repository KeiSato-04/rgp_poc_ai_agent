"""
Document Manager Lambda
社内マニュアルドキュメント (PDF等) の CRUD と Knowledge Base の同期トリガー
対象プレフィックス: manuals/ (社内マニュアル専用)
人材情報 (personnel/) は PPTX Processor Lambda が管理する
"""
import json
import os
import base64
import logging
import urllib.parse
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client("s3")
bedrock_agent = boto3.client("bedrock-agent", region_name=os.environ.get("AWS_DEFAULT_REGION", "ap-northeast-1"))

DOCUMENT_BUCKET = os.environ["DOCUMENT_BUCKET"]
KNOWLEDGE_BASE_ID = os.environ["KNOWLEDGE_BASE_ID"]
MANUAL_DATA_SOURCE_ID = os.environ["MANUAL_DATA_SOURCE_ID"]

# 社内マニュアル用プレフィックス
MANUALS_PREFIX = "manuals/"

ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "text/plain",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
MAX_FILE_SIZE_MB = 50


def lambda_handler(event, context):
    """メインハンドラー"""
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "")

    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    user_id = claims.get("sub", "anonymous")

    logger.info(f"Document request - method: {method}, path: {path}, userId: {user_id}")

    try:
        if method == "GET" and path.endswith("/documents"):
            return handle_list_documents()
        elif method == "POST" and path.endswith("/documents"):
            return handle_upload_document(event, user_id)
        elif method == "DELETE" and "/documents/" in path:
            file_name = event.get("pathParameters", {}).get("fileName", "")
            file_name = urllib.parse.unquote(file_name)
            return handle_delete_document(file_name, user_id)
        else:
            return _response(405, {"error": "Method Not Allowed"})
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return _response(500, {"error": "Internal server error"})


def handle_list_documents():
    """manuals/ 配下のドキュメント一覧を返す (メタデータファイルは除外)"""
    try:
        paginator = s3.get_paginator("list_objects_v2")
        pages = paginator.paginate(Bucket=DOCUMENT_BUCKET, Prefix=MANUALS_PREFIX)

        documents = []
        for page in pages:
            for obj in page.get("Contents", []):
                key = obj["Key"]
                # ディレクトリ・メタデータファイルを除外
                if key.endswith("/") or key.endswith(".metadata.json"):
                    continue
                documents.append({
                    "key": key,
                    "fileName": key.split("/")[-1],
                    "prefix": "manuals",
                    "size": obj["Size"],
                    "lastModified": obj["LastModified"].isoformat(),
                    "etag": obj.get("ETag", "").strip('"'),
                })

        return _response(200, {
            "documents": sorted(documents, key=lambda x: x["lastModified"], reverse=True),
            "count": len(documents),
        })
    except ClientError as e:
        logger.error(f"S3 list error: {e}")
        return _response(500, {"error": "ドキュメント一覧の取得に失敗しました"})


def handle_upload_document(event, user_id):
    """社内マニュアルを S3 の manuals/ にアップロードし KB 同期をトリガー"""
    try:
        body = json.loads(event.get("body", "{}"))
    except json.JSONDecodeError:
        return _response(400, {"error": "Invalid JSON body"})

    file_name = body.get("fileName", "").strip()
    file_content_b64 = body.get("fileContent", "")
    content_type = body.get("contentType", "application/pdf")

    # バリデーション
    if not file_name:
        return _response(400, {"error": "fileName is required"})
    if not file_content_b64:
        return _response(400, {"error": "fileContent is required"})
    if content_type not in ALLOWED_CONTENT_TYPES:
        return _response(400, {"error": f"許可されていないファイル形式です: {content_type}"})

    try:
        file_content = base64.b64decode(file_content_b64)
    except Exception:
        return _response(400, {"error": "fileContent の Base64 デコードに失敗しました"})

    if len(file_content) > MAX_FILE_SIZE_MB * 1024 * 1024:
        return _response(400, {"error": f"ファイルサイズが {MAX_FILE_SIZE_MB}MB を超えています"})

    # manuals/ プレフィックスに保存
    s3_key = f"{MANUALS_PREFIX}{file_name}"
    now_iso = datetime.now(timezone.utc).isoformat()

    try:
        s3.put_object(
            Bucket=DOCUMENT_BUCKET,
            Key=s3_key,
            Body=file_content,
            ContentType=content_type,
            Metadata={
                "uploaded-by": user_id,
                "category": "manual",
                "uploaded-at": now_iso,
            },
        )
        logger.info(f"Uploaded: s3://{DOCUMENT_BUCKET}/{s3_key} ({len(file_content)} bytes)")

        # Bedrock KB メタデータファイルを同時に保存 (カテゴリフィルタ用)
        kb_metadata = {
            "metadataAttributes": {
                "category": "manual",
                "fileName": file_name,
                "uploadedBy": user_id,
            }
        }
        s3.put_object(
            Bucket=DOCUMENT_BUCKET,
            Key=f"{s3_key}.metadata.json",
            Body=json.dumps(kb_metadata, ensure_ascii=False).encode("utf-8"),
            ContentType="application/json",
        )
    except ClientError as e:
        logger.error(f"S3 put_object error: {e}")
        return _response(500, {"error": "ファイルのアップロードに失敗しました"})

    ingestion_job_id = _trigger_kb_sync()

    return _response(200, {
        "message": "社内マニュアルをアップロードしました",
        "key": s3_key,
        "fileName": file_name,
        "prefix": "manuals",
        "size": len(file_content),
        "ingestionJobId": ingestion_job_id,
    })


def handle_delete_document(file_name, user_id):
    """manuals/ からドキュメントを削除"""
    if not file_name:
        return _response(400, {"error": "fileName is required"})

    s3_key = f"{MANUALS_PREFIX}{file_name}"
    metadata_key = f"{s3_key}.metadata.json"
    deleted_keys = []

    for key in [s3_key, metadata_key]:
        try:
            s3.head_object(Bucket=DOCUMENT_BUCKET, Key=key)
            s3.delete_object(Bucket=DOCUMENT_BUCKET, Key=key)
            deleted_keys.append(key)
            logger.info(f"Deleted: s3://{DOCUMENT_BUCKET}/{key}")
        except ClientError as e:
            if e.response["Error"]["Code"] in ("404", "NoSuchKey"):
                pass  # メタデータファイルが存在しない場合は無視
            else:
                logger.error(f"S3 delete error for {key}: {e}")
                return _response(500, {"error": "ドキュメントの削除に失敗しました"})

    if not any(k == s3_key for k in deleted_keys):
        return _response(404, {"error": f"ファイルが見つかりません: {file_name}"})

    ingestion_job_id = _trigger_kb_sync()

    return _response(200, {
        "message": "ドキュメントを削除しました",
        "deletedKeys": deleted_keys,
        "ingestionJobId": ingestion_job_id,
    })


def _trigger_kb_sync():
    """社内マニュアル Knowledge Base を再同期"""
    try:
        response = bedrock_agent.start_ingestion_job(
            knowledgeBaseId=KNOWLEDGE_BASE_ID,
            dataSourceId=MANUAL_DATA_SOURCE_ID,
            description="Triggered by document change",
        )
        job_id = response["ingestionJob"]["ingestionJobId"]
        logger.info(f"Started KB manual ingestion job: {job_id}")
        return job_id
    except ClientError as e:
        error_code = e.response["Error"]["Code"]
        if error_code in ("ConflictException", "ThrottlingException"):
            logger.warning(f"KB sync skipped (already running or throttled): {e}")
            return None
        logger.error(f"Failed to start KB ingestion: {e}")
        return None


def lambda_handler(event, context):
    """メインハンドラー"""
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "")

    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    user_id = claims.get("sub", "anonymous")

    logger.info(f"Document request - method: {method}, path: {path}, userId: {user_id}")

    try:
        if method == "GET" and path.endswith("/documents"):
            return handle_list_documents()
        elif method == "POST" and path.endswith("/documents"):
            return handle_upload_document(event, user_id)
        elif method == "DELETE" and "/documents/" in path:
            file_name = event.get("pathParameters", {}).get("fileName", "")
            file_name = urllib.parse.unquote(file_name)
            return handle_delete_document(file_name, user_id)
        else:
            return _response(405, {"error": "Method Not Allowed"})
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return _response(500, {"error": "Internal server error"})


def handle_list_documents():
    """S3 バケット内のドキュメント一覧を返す"""
    try:
        paginator = s3.get_paginator("list_objects_v2")
        pages = paginator.paginate(Bucket=DOCUMENT_BUCKET, Prefix="documents/")

        documents = []
        for page in pages:
            for obj in page.get("Contents", []):
                key = obj["Key"]
                if key.endswith("/"):
                    continue
                documents.append({
                    "key": key,
                    "fileName": key.split("/")[-1],
                    "size": obj["Size"],
                    "lastModified": obj["LastModified"].isoformat(),
                    "etag": obj.get("ETag", "").strip('"'),
                })

        return _response(200, {
            "documents": sorted(documents, key=lambda x: x["lastModified"], reverse=True),
            "count": len(documents),
        })
    except ClientError as e:
        logger.error(f"S3 list error: {e}")
        return _response(500, {"error": "ドキュメント一覧の取得に失敗しました"})


def handle_upload_document(event, user_id):
    """ドキュメントを S3 にアップロードし KB 同期をトリガー"""
    try:
        body = json.loads(event.get("body", "{}"))
    except json.JSONDecodeError:
        return _response(400, {"error": "Invalid JSON body"})

    file_name = body.get("fileName", "").strip()
    file_content_b64 = body.get("fileContent", "")
    content_type = body.get("contentType", "application/pdf")
    category = body.get("category", "general")  # "manual" | "personnel" | "general"

    # バリデーション
    if not file_name:
        return _response(400, {"error": "fileName is required"})
    if not file_content_b64:
        return _response(400, {"error": "fileContent is required"})
    if content_type not in ALLOWED_CONTENT_TYPES:
        return _response(400, {"error": f"許可されていないファイル形式です: {content_type}"})

    # ファイルサイズチェック
    try:
        file_content = base64.b64decode(file_content_b64)
    except Exception:
        return _response(400, {"error": "fileContent の Base64 デコードに失敗しました"})

    if len(file_content) > MAX_FILE_SIZE_MB * 1024 * 1024:
        return _response(400, {"error": f"ファイルサイズが {MAX_FILE_SIZE_MB}MB を超えています"})

    # S3 に保存
    s3_key = f"documents/{category}/{file_name}"
    metadata = {
        "uploaded-by": user_id,
        "category": category,
        "uploaded-at": datetime.now(timezone.utc).isoformat(),
    }

    try:
        s3.put_object(
            Bucket=DOCUMENT_BUCKET,
            Key=s3_key,
            Body=file_content,
            ContentType=content_type,
            Metadata=metadata,
        )
        logger.info(f"Uploaded: s3://{DOCUMENT_BUCKET}/{s3_key} ({len(file_content)} bytes)")
    except ClientError as e:
        logger.error(f"S3 put_object error: {e}")
        return _response(500, {"error": "ファイルのアップロードに失敗しました"})

    # KB 同期をトリガー (非同期)
    ingestion_job_id = _trigger_kb_sync()

    return _response(200, {
        "message": "ドキュメントをアップロードしました",
        "key": s3_key,
        "fileName": file_name,
        "category": category,
        "size": len(file_content),
        "ingestionJobId": ingestion_job_id,
    })


def handle_delete_document(file_name, user_id):
    """ドキュメントを S3 から削除し KB 同期をトリガー"""
    if not file_name:
        return _response(400, {"error": "fileName is required"})

    # ファイルの存在確認と削除
    deleted_keys = []
    prefixes = ["documents/manual/", "documents/personnel/", "documents/general/", "documents/"]

    for prefix in prefixes:
        s3_key = f"{prefix}{file_name}" if not file_name.startswith(prefix) else file_name
        try:
            s3.head_object(Bucket=DOCUMENT_BUCKET, Key=s3_key)
            s3.delete_object(Bucket=DOCUMENT_BUCKET, Key=s3_key)
            deleted_keys.append(s3_key)
            logger.info(f"Deleted: s3://{DOCUMENT_BUCKET}/{s3_key}")
            break
        except ClientError as e:
            if e.response["Error"]["Code"] == "404":
                continue
            logger.error(f"S3 error: {e}")
            return _response(500, {"error": "ドキュメントの削除に失敗しました"})

    if not deleted_keys:
        return _response(404, {"error": f"ファイルが見つかりません: {file_name}"})

    # KB 同期をトリガー
    ingestion_job_id = _trigger_kb_sync()

    return _response(200, {
        "message": "ドキュメントを削除しました",
        "deletedKeys": deleted_keys,
        "ingestionJobId": ingestion_job_id,
    })


def _trigger_kb_sync():
    """Knowledge Base の再同期ジョブを開始"""
    try:
        response = bedrock_agent.start_ingestion_job(
            knowledgeBaseId=KNOWLEDGE_BASE_ID,
            dataSourceId=DATA_SOURCE_ID,
            description="Triggered by document change",
        )
        job_id = response["ingestionJob"]["ingestionJobId"]
        logger.info(f"Started KB ingestion job: {job_id}")
        return job_id
    except ClientError as e:
        # 同期中の場合は無視 (S3 イベントトリガーが処理する)
        error_code = e.response["Error"]["Code"]
        if error_code in ("ConflictException", "ThrottlingException"):
            logger.warning(f"KB sync skipped (already running or throttled): {e}")
            return None
        logger.error(f"Failed to start KB ingestion: {e}")
        return None


def _response(status_code, body):
    """API レスポンスを生成"""
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Authorization,Content-Type",
        },
        "body": json.dumps(body, ensure_ascii=False, default=str),
    }

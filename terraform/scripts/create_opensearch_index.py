"""
OpenSearch Serverless インデックス作成スクリプト
Bedrock Knowledge Base が使用するベクターインデックスを事前に作成する

使用方法:
  COLLECTION_ENDPOINT=https://xxx.ap-northeast-1.aoss.amazonaws.com \
  AWS_PROFILE=AWSStudy \
  AWS_DEFAULT_REGION=ap-northeast-1 \
  INDEX_NAME=bedrock-kb-index \
  python scripts/create_opensearch_index.py
"""
import os
import sys
import json
import time
import logging

import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

try:
    import urllib.request
    import urllib.error
    import urllib.parse
except ImportError:
    pass

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def get_aws_session():
    profile = os.environ.get("AWS_PROFILE", "AWSStudy")
    region = os.environ.get("AWS_DEFAULT_REGION", "ap-northeast-1")
    assume_role_arn = os.environ.get("ASSUME_ROLE_ARN", "")

    base_session = boto3.Session(profile_name=profile, region_name=region)

    # SSO ロールはパスが / 以外のため AOSS が認識しない。
    # bedrock_kb ロール（パス /）を AssumeRole して使う。
    if assume_role_arn:
        sts = base_session.client("sts")
        creds = sts.assume_role(
            RoleArn=assume_role_arn,
            RoleSessionName="opensearch-index-setup",
        )["Credentials"]
        session = boto3.Session(
            aws_access_key_id=creds["AccessKeyId"],
            aws_secret_access_key=creds["SecretAccessKey"],
            aws_session_token=creds["SessionToken"],
            region_name=region,
        )
        logger.info(f"Assumed role: {assume_role_arn}")
        return session

    return base_session


def sign_request(session, method, url, body=None):
    """AWS SigV4 で署名したリクエストを生成"""
    import hashlib
    credentials = session.get_credentials().get_frozen_credentials()
    region = session.region_name or "ap-northeast-1"

    request = AWSRequest(method=method, url=url, data=body)
    # AOSS requires x-amz-content-sha256 to be included in signed headers
    payload = body if body else b""
    request.headers["x-amz-content-sha256"] = hashlib.sha256(payload).hexdigest()
    if body:
        request.headers["Content-Type"] = "application/json"
    SigV4Auth(credentials, "aoss", region).add_auth(request)
    return dict(request.headers), request.body


def create_index(collection_endpoint, index_name, session, max_retries=5):
    """ベクターインデックスを作成"""
    url = f"{collection_endpoint}/{index_name}"

    # インデックスのマッピング (Bedrock Knowledge Base 用)
    index_body = json.dumps({
        "settings": {
            "index": {
                "knn": True,
                "knn.algo_param.ef_search": 512,
                "number_of_shards": 2,
                "number_of_replicas": 0,
            }
        },
        "mappings": {
            "properties": {
                # ベクターフィールド (Titan Embed Text v2: 1024次元)
                "bedrock-knowledge-base-default-vector": {
                    "type": "knn_vector",
                    "dimension": 1024,
                    "method": {
                        "name": "hnsw",
                        "engine": "faiss",
                        "space_type": "l2",
                        "parameters": {
                            "ef_construction": 512,
                            "m": 16,
                        },
                    },
                },
                # テキストチャンク
                "AMAZON_BEDROCK_TEXT_CHUNK": {
                    "type": "text",
                    "index": True,
                },
                # メタデータ (ファイル名、ページ番号等)
                "AMAZON_BEDROCK_METADATA": {
                    "type": "text",
                    "index": False,
                },
            }
        }
    })

    # インデックスが既に存在するか確認
    logger.info(f"Checking if index '{index_name}' exists at {collection_endpoint}")

    for attempt in range(max_retries):
        try:
            headers, body = sign_request(session, "HEAD", url)

            req = urllib.request.Request(url, headers=headers, method="HEAD")
            with urllib.request.urlopen(req, timeout=30) as resp:
                if resp.status == 200:
                    logger.info(f"Index '{index_name}' already exists. Skipping creation.")
                    return True

        except urllib.error.HTTPError as e:
            if e.code == 404:
                logger.info(f"Index '{index_name}' does not exist. Creating...")
                break
            elif e.code in (401, 403):
                logger.warning(f"Authorization error (attempt {attempt + 1}/{max_retries}): {e.code}")
                if attempt < max_retries - 1:
                    wait = (attempt + 1) * 10
                    logger.info(f"Waiting {wait}s for IAM policy propagation...")
                    time.sleep(wait)
                    continue
                logger.error("Max retries reached for authorization. Check IAM/access policy.")
                sys.exit(1)
            else:
                logger.error(f"HTTP error checking index: {e.code}")
                break
        except Exception as e:
            logger.warning(f"Error checking index (attempt {attempt + 1}): {e}")
            if attempt < max_retries - 1:
                time.sleep(15)
                continue

    # インデックスを作成
    logger.info(f"Creating index '{index_name}'...")
    body_bytes = index_body.encode("utf-8")
    headers, _ = sign_request(session, "PUT", url, body=body_bytes)

    for attempt in range(max_retries):
        try:
            req = urllib.request.Request(url, data=body_bytes, headers=headers, method="PUT")
            with urllib.request.urlopen(req, timeout=30) as resp:
                response_body = json.loads(resp.read().decode("utf-8"))
                logger.info(f"Index created successfully: {response_body}")
                return True

        except urllib.error.HTTPError as e:
            error_body = e.read().decode("utf-8")
            if e.code == 400 and "resource_already_exists_exception" in error_body.lower():
                logger.info(f"Index '{index_name}' already exists (race condition). OK.")
                return True
            elif e.code in (401, 403):
                logger.warning(f"Auth error on creation (attempt {attempt + 1}): {error_body}")
                if attempt < max_retries - 1:
                    wait = (attempt + 1) * 15
                    logger.info(f"Waiting {wait}s for policy propagation...")
                    time.sleep(wait)
                    # 署名を再生成
                    headers, _ = sign_request(session, "PUT", url, body=body_bytes)
                    continue
                logger.error("Max retries reached. Check OpenSearch Serverless access policy.")
                sys.exit(1)
            else:
                logger.error(f"HTTP error creating index: {e.code} - {error_body}")
                sys.exit(1)
        except Exception as e:
            logger.error(f"Unexpected error creating index: {e}", exc_info=True)
            if attempt < max_retries - 1:
                time.sleep(10)
                continue
            sys.exit(1)

    return False


def main():
    collection_endpoint = os.environ.get("COLLECTION_ENDPOINT", "").rstrip("/")
    index_name = os.environ.get("INDEX_NAME", "bedrock-kb-index")

    if not collection_endpoint:
        logger.error("COLLECTION_ENDPOINT environment variable is required")
        sys.exit(1)

    if not collection_endpoint.startswith("https://"):
        logger.error("COLLECTION_ENDPOINT must start with https://")
        sys.exit(1)

    logger.info(f"Collection endpoint: {collection_endpoint}")
    logger.info(f"Index name: {index_name}")

    session = get_aws_session()
    logger.info(f"Using AWS profile: {os.environ.get('AWS_PROFILE', 'default')}")
    logger.info(f"Region: {session.region_name}")

    # コレクションがアクティブになるまで少し待機
    logger.info("Waiting for collection to be active (30s)...")
    time.sleep(30)

    success = create_index(collection_endpoint, index_name, session)

    if success:
        logger.info("OpenSearch index setup complete!")
        sys.exit(0)
    else:
        logger.error("Failed to create OpenSearch index")
        sys.exit(1)


if __name__ == "__main__":
    main()

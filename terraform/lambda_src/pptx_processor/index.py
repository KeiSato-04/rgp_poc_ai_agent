"""
PPTX Processor Lambda
S3 の pptx-source/ にアップロードされた PowerPoint を解析し、
構造化 Markdown テーブルとして personnel/ に保存して KB 同期を起動する。

処理フロー:
  1. S3 イベント受信 (pptx-source/*.pptx)
  2. python-pptx でスライド全体を解析
  3. テーブル・箇条書き・テキストを Markdown に変換
  4. personnel/{氏名}.md として保存
  5. personnel/{氏名}.md.metadata.json を保存 (KB メタデータ)
  6. Bedrock KB 人材データソースを再同期
"""
import json
import os
import io
import re
import logging
import urllib.parse
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

# python-pptx (Lambda デプロイ時に pip install 済み)
from pptx import Presentation
from pptx.util import Pt
from pptx.enum.text import PP_ALIGN

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client("s3")
bedrock_agent = boto3.client(
    "bedrock-agent",
    region_name=os.environ.get("AWS_DEFAULT_REGION", "ap-northeast-1"),
)

DOCUMENT_BUCKET = os.environ["DOCUMENT_BUCKET"]
KNOWLEDGE_BASE_ID = os.environ["KNOWLEDGE_BASE_ID"]
PERSONNEL_DATA_SOURCE_ID = os.environ["PERSONNEL_DATA_SOURCE_ID"]


# =====================================================
# エントリーポイント
# =====================================================
def lambda_handler(event, context):
    """S3 イベントから PPTX を取得して処理"""
    logger.info(f"Received event: {json.dumps(event)}")

    results = []
    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])

        logger.info(f"Processing: s3://{bucket}/{key}")

        try:
            result = _process_pptx(bucket, key)
            results.append(result)
        except Exception as e:
            logger.error(f"Failed to process {key}: {e}", exc_info=True)
            results.append({"key": key, "error": str(e)})

    return {"statusCode": 200, "body": json.dumps(results, ensure_ascii=False)}


# =====================================================
# PPTX 処理メイン
# =====================================================
def _process_pptx(bucket: str, key: str) -> dict:
    """PPTX を S3 から取得して Markdown 化し personnel/ に保存"""
    # S3 からファイルを取得
    try:
        obj = s3.get_object(Bucket=bucket, Key=key)
        pptx_bytes = obj["Body"].read()
    except ClientError as e:
        raise RuntimeError(f"S3 get_object failed: {e}")

    # PPTX を解析
    prs = Presentation(io.BytesIO(pptx_bytes))
    profile = _extract_profile(prs)

    # ファイル名から人名を推定 (例: CV_E_佐藤慧.pptx → 佐藤慧)
    raw_name = os.path.basename(key).replace(".pptx", "")
    person_name = _extract_person_name(raw_name, profile)

    # Markdown に変換
    markdown_content = _to_markdown(person_name, profile, key)

    # 出力先 S3 キー
    safe_name = re.sub(r"[^\w\u3000-\u9fff]", "_", person_name)
    output_key = f"personnel/{safe_name}.md"
    metadata_key = f"personnel/{safe_name}.md.metadata.json"

    # Markdown ファイルを保存
    # S3 メタデータは ASCII のみ許可されるため、日本語を含むファイル名・人名は URL エンコードする
    s3.put_object(
        Bucket=DOCUMENT_BUCKET,
        Key=output_key,
        Body=markdown_content.encode("utf-8"),
        ContentType="text/markdown; charset=utf-8",
        Metadata={
            "source-pptx": urllib.parse.quote(key, safe=""),
            "person-name": urllib.parse.quote(person_name, safe=""),
            "category": "personnel",
            "converted-at": datetime.now(timezone.utc).isoformat(),
        },
    )
    logger.info(f"Saved Markdown: s3://{DOCUMENT_BUCKET}/{output_key}")

    # Bedrock KB メタデータファイルを保存 (category フィルタ用)
    kb_metadata = {
        "metadataAttributes": {
            "category": "personnel",
            "personName": person_name,
            "sourcePptx": os.path.basename(key),
        }
    }
    s3.put_object(
        Bucket=DOCUMENT_BUCKET,
        Key=metadata_key,
        Body=json.dumps(kb_metadata, ensure_ascii=False).encode("utf-8"),
        ContentType="application/json",
    )
    logger.info(f"Saved KB metadata: s3://{DOCUMENT_BUCKET}/{metadata_key}")

    # KB 同期を起動
    job_id = _trigger_kb_sync()

    return {
        "pptxKey": key,
        "outputKey": output_key,
        "personName": person_name,
        "slideCount": len(prs.slides),
        "ingestionJobId": job_id,
    }


# =====================================================
# PPTX 解析: 構造情報を dict に格納
# =====================================================
def _extract_profile(prs: Presentation) -> dict:
    """全スライドから人材プロファイル情報を抽出"""
    profile = {
        "basic_info": {},       # 基本情報
        "skills": [],           # スキルセット
        "projects": [],         # プロジェクト経験
        "education": [],        # 学歴
        "certifications": [],   # 資格
        "other_sections": [],   # その他セクション
    }

    for slide_idx, slide in enumerate(prs.slides):
        slide_texts = _extract_slide_texts(slide)
        slide_tables = _extract_slide_tables(slide)

        # スライドの内容を解析してプロファイルに振り分け
        _categorize_slide(slide_idx, slide_texts, slide_tables, profile)

    return profile


def _extract_slide_texts(slide) -> list[dict]:
    """スライドからテキストを階層構造で抽出"""
    texts = []
    for shape in slide.shapes:
        if not shape.has_text_frame:
            continue
        for para in shape.text_frame.paragraphs:
            text = para.text.strip()
            if not text:
                continue
            level = para.level  # 0=見出し, 1以上=箇条書き
            texts.append({"text": text, "level": level})
    return texts


def _extract_slide_tables(slide) -> list[list[list[str]]]:
    """スライドからテーブルデータを抽出"""
    tables = []
    for shape in slide.shapes:
        if not shape.has_table:
            continue
        table_data = []
        for row in shape.table.rows:
            row_data = [cell.text.strip() for cell in row.cells]
            table_data.append(row_data)
        if table_data:
            tables.append(table_data)
    return tables


def _categorize_slide(slide_idx: int, texts: list, tables: list, profile: dict):
    """スライド内容を解析してプロファイルに振り分ける"""
    all_text = " ".join(t["text"] for t in texts).lower()

    # キーワードで判定
    if any(kw in all_text for kw in ["基本情報", "プロフィール", "profile", "氏名", "name"]):
        _parse_basic_info(texts, tables, profile)
    elif any(kw in all_text for kw in ["スキル", "技術", "skill", "technology", "expertise"]):
        _parse_skills(texts, tables, profile)
    elif any(kw in all_text for kw in ["プロジェクト", "職務経歴", "project", "experience", "業務経歴"]):
        _parse_projects(texts, tables, profile)
    elif any(kw in all_text for kw in ["学歴", "education", "大学", "university"]):
        _parse_education(texts, tables, profile)
    elif any(kw in all_text for kw in ["資格", "certification", "qualification", "取得"]):
        _parse_certifications(texts, tables, profile)
    else:
        # 分類できないスライドはそのまま保存
        if texts or tables:
            profile["other_sections"].append({
                "slide_index": slide_idx + 1,
                "texts": [t["text"] for t in texts],
                "tables": tables,
            })


def _parse_basic_info(texts: list, tables: list, profile: dict):
    """基本情報を解析"""
    # テーブル形式の場合
    for table in tables:
        for row in table:
            if len(row) >= 2:
                key, value = row[0].strip(), row[1].strip()
                if key and value:
                    profile["basic_info"][key] = value

    # テキスト形式の場合 (「キー: 値」または「キー：値」パターン)
    for item in texts:
        text = item["text"]
        for sep in [":", "：", " - "]:
            if sep in text:
                parts = text.split(sep, 1)
                if len(parts) == 2:
                    k, v = parts[0].strip(), parts[1].strip()
                    if k and v and len(k) < 20:
                        profile["basic_info"][k] = v
                    break


def _parse_skills(texts: list, tables: list, profile: dict):
    """スキルセットを解析"""
    # テーブル形式
    for table in tables:
        for row in table:
            if len(row) >= 2:
                profile["skills"].append({
                    "category": row[0].strip(),
                    "skills": row[1].strip(),
                    "level": row[2].strip() if len(row) > 2 else "",
                })

    # 箇条書き形式
    if not profile["skills"]:
        current_category = "その他"
        for item in texts:
            if item["level"] == 0 and item["text"] not in ["スキルセット", "技術スキル", "Skills"]:
                current_category = item["text"]
            elif item["level"] > 0:
                profile["skills"].append({
                    "category": current_category,
                    "skills": item["text"],
                    "level": "",
                })


def _parse_projects(texts: list, tables: list, profile: dict):
    """プロジェクト経験を解析"""
    # テーブル形式
    for table in tables:
        if len(table) > 1:
            # ヘッダー行を除いてデータを取得
            header = table[0]
            for row in table[1:]:
                if len(row) >= 2 and any(cell.strip() for cell in row):
                    project = {}
                    for i, col in enumerate(header):
                        if i < len(row) and row[i].strip():
                            project[col.strip()] = row[i].strip()
                    if project:
                        profile["projects"].append(project)

    # テキスト形式
    if not profile["projects"] and texts:
        current_project = {}
        for item in texts:
            text = item["text"]
            if item["level"] == 0 and len(text) < 30:
                if current_project:
                    profile["projects"].append(current_project)
                current_project = {"タイトル": text}
            elif item["level"] > 0 and current_project:
                for sep in [":", "："]:
                    if sep in text:
                        k, v = text.split(sep, 1)
                        current_project[k.strip()] = v.strip()
                        break
                else:
                    current_project.setdefault("詳細", [])
                    if isinstance(current_project["詳細"], list):
                        current_project["詳細"].append(text)

        if current_project:
            profile["projects"].append(current_project)


def _parse_education(texts: list, tables: list, profile: dict):
    """学歴を解析"""
    for table in tables:
        for row in table:
            if any(cell.strip() for cell in row):
                profile["education"].append(row)

    if not profile["education"]:
        for item in texts:
            if item["level"] > 0 and item["text"]:
                profile["education"].append([item["text"]])


def _parse_certifications(texts: list, tables: list, profile: dict):
    """資格を解析"""
    for table in tables:
        for row in table:
            if any(cell.strip() for cell in row):
                profile["certifications"].append({
                    "name": row[0].strip() if row else "",
                    "date": row[1].strip() if len(row) > 1 else "",
                })

    if not profile["certifications"]:
        for item in texts:
            if item["level"] > 0 and item["text"]:
                profile["certifications"].append({"name": item["text"], "date": ""})


# =====================================================
# Markdown 生成
# =====================================================
def _to_markdown(person_name: str, profile: dict, source_key: str) -> str:
    """プロファイル dict を Markdown に変換"""
    lines = []
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    lines.append(f"# 人材プロファイル: {person_name}")
    lines.append("")
    lines.append(f"**更新日**: {now}  ")
    lines.append(f"**ソース**: {os.path.basename(source_key)}  ")
    lines.append("")
    lines.append("---")
    lines.append("")

    # 基本情報
    if profile["basic_info"]:
        lines.append("## 基本情報")
        lines.append("")
        lines.append("| 項目 | 内容 |")
        lines.append("|------|------|")
        for key, value in profile["basic_info"].items():
            lines.append(f"| {key} | {value} |")
        lines.append("")

    # スキルセット
    if profile["skills"]:
        lines.append("## スキルセット")
        lines.append("")
        lines.append("| カテゴリ | スキル・技術 | レベル |")
        lines.append("|----------|-------------|--------|")
        for skill in profile["skills"]:
            cat = skill.get("category", "")
            sk = skill.get("skills", "")
            lv = skill.get("level", "")
            lines.append(f"| {cat} | {sk} | {lv} |")
        lines.append("")

    # プロジェクト経験
    if profile["projects"]:
        lines.append("## プロジェクト経験")
        lines.append("")
        # 全プロジェクトのキーを収集
        all_keys = []
        for p in profile["projects"]:
            for k in p.keys():
                if k not in all_keys and k != "詳細":
                    all_keys.append(k)

        if all_keys:
            header = " | ".join(all_keys)
            separator = " | ".join(["---"] * len(all_keys))
            lines.append(f"| {header} |")
            lines.append(f"| {separator} |")
            for p in profile["projects"]:
                row = " | ".join(str(p.get(k, "")) for k in all_keys)
                lines.append(f"| {row} |")
        else:
            for i, p in enumerate(profile["projects"], 1):
                lines.append(f"### プロジェクト {i}")
                for k, v in p.items():
                    if k == "詳細" and isinstance(v, list):
                        lines.append(f"- **{k}**: {', '.join(v)}")
                    else:
                        lines.append(f"- **{k}**: {v}")
        lines.append("")

    # 学歴
    if profile["education"]:
        lines.append("## 学歴")
        lines.append("")
        for edu in profile["education"]:
            if isinstance(edu, list):
                lines.append(f"- {' / '.join(c for c in edu if c)}")
            else:
                lines.append(f"- {edu}")
        lines.append("")

    # 資格
    if profile["certifications"]:
        lines.append("## 資格・認定")
        lines.append("")
        lines.append("| 資格名 | 取得年月 |")
        lines.append("|--------|----------|")
        for cert in profile["certifications"]:
            name = cert.get("name", "")
            date = cert.get("date", "")
            lines.append(f"| {name} | {date} |")
        lines.append("")

    # その他セクション
    for section in profile["other_sections"]:
        lines.append(f"## スライド {section['slide_index']}")
        lines.append("")
        for text in section["texts"]:
            lines.append(f"- {text}")
        for table in section["tables"]:
            if table:
                header = " | ".join(table[0])
                sep = " | ".join(["---"] * len(table[0]))
                lines.append(f"| {header} |")
                lines.append(f"| {sep} |")
                for row in table[1:]:
                    lines.append(f"| {' | '.join(row)} |")
        lines.append("")

    return "\n".join(lines)


def _extract_person_name(filename: str, profile: dict) -> str:
    """ファイル名またはプロファイルから人名を取得"""
    # プロファイルの基本情報から氏名を探す
    for key in ["氏名", "名前", "Name", "name", "お名前"]:
        if key in profile["basic_info"]:
            return profile["basic_info"][key]

    # ファイル名から推定 (例: CV_E_佐藤慧 → 佐藤慧)
    patterns = [
        r"CV_[A-Z]_(.+)$",          # CV_E_佐藤慧
        r"CV_(.+)$",                 # CV_佐藤慧
        r"【.+】CV_[A-Z]_(.+)$",    # 【会社名】CV_E_佐藤慧
    ]
    for pattern in patterns:
        m = re.search(pattern, filename)
        if m:
            return m.group(1).strip()

    # それ以外はファイル名をそのまま使用
    return re.sub(r"【[^】]+】", "", filename).strip() or filename


def _trigger_kb_sync() -> str | None:
    """人材ナレッジベースのデータソースを再同期"""
    try:
        response = bedrock_agent.start_ingestion_job(
            knowledgeBaseId=KNOWLEDGE_BASE_ID,
            dataSourceId=PERSONNEL_DATA_SOURCE_ID,
            description="Auto-sync triggered by PPTX processing",
        )
        job_id = response["ingestionJob"]["ingestionJobId"]
        logger.info(f"Started KB personnel ingestion job: {job_id}")
        return job_id
    except ClientError as e:
        error_code = e.response["Error"]["Code"]
        if error_code in ("ConflictException", "ThrottlingException"):
            logger.warning(f"KB sync skipped (already running): {e}")
            return None
        logger.error(f"Failed to start KB ingestion: {e}")
        return None

"""
Chat Handler Lambda
Bedrock Agent (A: RAG / B: Web Search) を呼び出し、会話履歴を DynamoDB に保存する
"""
import json
import os
import re
import uuid
import time
import logging
from datetime import datetime, timezone

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# 接続/読み込みタイムアウトを明示。VPC エンドポイント未到達などで
# ソケットがハングし API Gateway (29s) より先にエラー応答できるようにする。
_AGENT_CFG = Config(
    connect_timeout=3,
    read_timeout=26,
    retries={"max_attempts": 1, "mode": "standard"},
)
_RUNTIME_CFG = Config(
    connect_timeout=3,
    read_timeout=8,
    retries={"max_attempts": 1, "mode": "standard"},
)

bedrock_agent_runtime = boto3.client(
    "bedrock-agent-runtime",
    region_name=os.environ.get("AWS_REGION_NAME", "ap-northeast-1"),
    config=_AGENT_CFG,
)
bedrock_runtime = boto3.client(
    "bedrock-runtime",
    region_name=os.environ.get("AWS_REGION_NAME", "ap-northeast-1"),
    config=_RUNTIME_CFG,
)
dynamodb = boto3.resource("dynamodb")
# presigned URL 用 S3 クライアント (VPC エンドポイント経由・SigV4)
s3 = boto3.client(
    "s3",
    region_name=os.environ.get("AWS_REGION_NAME", "ap-northeast-1"),
    config=Config(signature_version="s3v4"),
)
DOCUMENT_BUCKET = os.environ.get("DOCUMENT_BUCKET", "sato-agent-study-document")

# 47 都道府県 (注文検索の県絞り込み用)
PREFECTURES = [
    "北海道", "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県",
    "茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "東京都", "神奈川県",
    "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県",
    "岐阜県", "静岡県", "愛知県", "三重県",
    "滋賀県", "京都府", "大阪府", "兵庫県", "奈良県", "和歌山県",
    "鳥取県", "島根県", "岡山県", "広島県", "山口県",
    "徳島県", "香川県", "愛媛県", "高知県",
    "福岡県", "佐賀県", "長崎県", "熊本県", "大分県", "宮崎県", "鹿児島県", "沖縄県",
]

AGENT_A_ID = os.environ["AGENT_A_ID"]
AGENT_A_ALIAS_ID = os.environ["AGENT_A_ALIAS_ID"]
AGENT_B_ID = os.environ["AGENT_B_ID"]
AGENT_B_ALIAS_ID = os.environ["AGENT_B_ALIAS_ID"]
CONVERSATIONS_TABLE = os.environ["CONVERSATIONS_TABLE"]
MESSAGES_TABLE = os.environ["MESSAGES_TABLE"]
KNOWLEDGE_BASE_ID = os.environ["KNOWLEDGE_BASE_ID"]
SUGGESTION_MODEL_ID = "jp.anthropic.claude-haiku-4-5-20251001-v1:0"

# searchScope → 使用する Bedrock Agent (完全分離)
#   manual    : Agent A (社内マニュアルのみ)
#   personnel : Agent A (人材プロファイルのみ)
#   orders    : Agent A (注文情報 — 納品書 + 製品仕様書)
#   web       : Agent B (インターネット検索専用)
# documents (旧) は manual にフォールバック (下位互換)
SCOPE_AGENTS = {
    "manual": (AGENT_A_ID, AGENT_A_ALIAS_ID),
    "personnel": (AGENT_A_ID, AGENT_A_ALIAS_ID),
    "orders": (AGENT_A_ID, AGENT_A_ALIAS_ID),
    "web": (AGENT_B_ID, AGENT_B_ALIAS_ID),
}

# searchScope → KB メタデータフィルタ (スコープごとに完全独立)
SCOPE_KB_FILTERS = {
    "manual": {"equals": {"key": "category", "value": "manual"}},
    "personnel": {"equals": {"key": "category", "value": "personnel"}},
    "orders": {"equals": {"key": "category", "value": "orders"}},
}

# manual スコープでの topic 検出キーワード → メタデータ topic 値
# 質問にこれらのキーワードが出現すれば、対応するマニュアルだけに絞り込む
_MANUAL_TOPIC_KEYWORDS = [
    ("work_rules",   ["就業規則", "服務規律", "勤務規則", "懲戒"]),
    ("paid_leave",   ["有給休暇", "年休", "有休", "休暇申請"]),
    ("expense",      ["経費精算", "経費申請", "立替", "立て替え", "経費"]),
    ("business_trip", ["出張申請", "出張旅費", "出張"]),
]


def _detect_manual_topics(query: str) -> list:
    """質問文からマニュアル topic を検出する。複数該当すれば全て返す。"""
    if not query:
        return []
    hits = []
    for topic, kws in _MANUAL_TOPIC_KEYWORDS:
        for kw in kws:
            if kw in query:
                hits.append(topic)
                break
    return hits


def lambda_handler(event, context):
    """メインハンドラー"""
    logger.info(f"Event keys: {list(event.keys())}, method/path detection start")
    # Warm-up ping (EventBridge schedule) - 何もせず即時 return してコンテナを起こしておく
    if event.get("warmup") is True or event.get("source") == "aws.events":
        logger.info("Warmup ping received")
        return {"statusCode": 200, "body": "warm"}
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    # CloudFront → Function URL 経由の場合、rawPath は元のパスを保持
    path = event.get("rawPath", "") or event.get("path", "")

    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    user_id = claims.get("sub", "anonymous")

    logger.info(f"Routing: method={method}, path={path}, isBase64={event.get('isBase64Encoded')}")

    # CORS preflight
    if method == "OPTIONS":
        return _response(204, {})

    try:
        if method == "POST" and path.endswith("/chat"):
            return handle_chat(event, user_id, context)
        elif method == "GET" and path.endswith("/documents/url"):
            return handle_get_document_url(event)
        elif method == "GET" and "/conversations" in path and "/messages" not in path:
            return handle_get_conversations(user_id)
        elif method == "GET" and "/messages" in path:
            conversation_id = event.get("pathParameters", {}).get("conversationId")
            return handle_get_messages(user_id, conversation_id)
        elif method == "DELETE" and "/conversations/" in path:
            conversation_id = event.get("pathParameters", {}).get("conversationId")
            return handle_delete_conversation(user_id, conversation_id)
        else:
            logger.warning(f"No route matched: method={method}, path={path}")
            return _response(405, {"error": f"Method Not Allowed: {method} {path}"})
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return _response(500, {"error": "Internal server error"})


def _decode_body(event) -> str:
    """Function URL / API Gateway の body を文字列として返す (base64 デコード対応)"""
    raw = event.get("body", "") or ""
    if event.get("isBase64Encoded"):
        import base64
        try:
            raw = base64.b64decode(raw).decode("utf-8")
        except Exception as e:
            logger.error(f"Base64 decode failed: {e}")
            raw = ""
    return raw


def handle_chat(event, user_id, context=None):
    """チャット処理: Bedrock Agent を呼び出し結果を返す"""
    raw_body = _decode_body(event)
    try:
        body = json.loads(raw_body) if raw_body else {}
    except json.JSONDecodeError as e:
        logger.error(f"JSON parse error: {e}, body[:200]={raw_body[:200]}")
        return _response(400, {"error": "Invalid JSON body"})

    message = body.get("message", "").strip()
    if not message:
        return _response(400, {"error": "message is required"})

    session_id = body.get("sessionId") or str(uuid.uuid4())
    conversation_id = body.get("conversationId") or str(uuid.uuid4())
    title = body.get("title", message[:50])
    raw_scope = body.get("searchScope", "manual")
    # 旧スコープ名を互換マッピングして受け付ける
    _LEGACY_SCOPE_MAP = {
        "documents": "manual",
        "all": "manual",
    }
    search_scope = _LEGACY_SCOPE_MAP.get(raw_scope, raw_scope)
    if search_scope not in SCOPE_AGENTS:
        search_scope = "manual"
    user_profile = body.get("userProfile", {})
    mode = body.get("mode") or "standard"
    temperature = body.get("temperature")
    max_tokens = body.get("maxTokens")

    logger.info(f"Chat request - userId: {user_id}, scope: {search_scope}, mode: {mode}, temp: {temperature}, maxTokens: {max_tokens}, message: {message[:100]}")

    # mode / userProfile を踏まえた前置きを inputText に組み立てる
    # Bedrock Agent はリクエスト毎の inference param 上書きが難しいため、指示文として先頭に挿入する
    prefix_lines = []
    mode_directive = {
        "concise": "回答は要点のみ簡潔に (3-5 行程度)。",
        "detailed": "回答は背景・根拠・具体例まで含めて詳細に。",
        "standard": "",
    }.get(mode, "")
    if mode_directive:
        prefix_lines.append(f"[応答モード] {mode_directive}")
    # 回答の幅 (temperature) を文体ガイドに変換
    try:
        if temperature is not None:
            t = float(temperature)
            if t <= 0.3:
                prefix_lines.append("[文体] 事実と根拠のみ淡々と。装飾や推測は避ける。")
            elif t >= 0.8:
                prefix_lines.append("[文体] 多角的な視点で柔軟に。比喩や例示を交えてよい。")
    except (TypeError, ValueError):
        pass
    # 最大トークン → おおよその文字数上限
    try:
        if max_tokens is not None:
            mt = int(max_tokens)
            approx_chars = max(200, int(mt * 1.3))
            prefix_lines.append(f"[文量制限] 回答は日本語でおよそ {approx_chars} 文字以内に収める。")
    except (TypeError, ValueError):
        pass
    if user_profile.get("name"):
        prefix_lines.append(f"[利用者] 氏名: {user_profile['name']}")
    if user_profile.get("role"):
        prefix_lines[-1] += f" / 役職: {user_profile['role']}"
    if user_profile.get("department"):
        prefix_lines[-1] += f" / 部署: {user_profile['department']}"
    if user_profile.get("context"):
        prefix_lines.append(f"[利用者の補足情報] {user_profile['context']}")
    input_text = ("\n".join(prefix_lines) + "\n\n[質問] " + message) if prefix_lines else message

    # sessionState の構築
    session_state = {}

    # ユーザープロファイルをセッション属性として注入
    if user_profile:
        prompt_attrs = {}
        if user_profile.get("name"):
            prompt_attrs["userName"] = user_profile["name"]
        if user_profile.get("role"):
            prompt_attrs["userRole"] = user_profile["role"]
        if user_profile.get("department"):
            prompt_attrs["userDepartment"] = user_profile["department"]
        if user_profile.get("context"):
            prompt_attrs["userContext"] = user_profile["context"]
        if prompt_attrs:
            session_state["promptSessionAttributes"] = prompt_attrs

    # searchScope ごとに使う Agent を切り替える (スコープ完全分離)
    target_agent_id, target_agent_alias = SCOPE_AGENTS[search_scope]
    logger.info(f"Using agent {target_agent_id}/{target_agent_alias} for scope={search_scope}")

    # documents / orders はナレッジベースに metadata filter を適用 (カテゴリで絞り込み)
    kb_filter = SCOPE_KB_FILTERS.get(search_scope)
    # manual スコープでは質問テキストから topic を検出して該当マニュアルだけに絞る
    if search_scope == "manual":
        detected_topics = _detect_manual_topics(message)
        if detected_topics:
            if len(detected_topics) == 1:
                topic_filter = {"equals": {"key": "topic", "value": detected_topics[0]}}
            else:
                topic_filter = {"in": {"key": "topic", "value": detected_topics}}
            kb_filter = {
                "andAll": [
                    {"equals": {"key": "category", "value": "manual"}},
                    topic_filter,
                ]
            }
            logger.info(f"manual scope: detected topics={detected_topics}, filter={kb_filter}")
    # orders スコープでは質問テキストから都道府県名・型番を検出してフィルタを動的に追加
    if search_scope == "orders":
        detected_prefs = _detect_prefectures(message)
        detected_models = _detect_model_numbers(message)
        and_clauses = [{"equals": {"key": "category", "value": "orders"}}]

        # 型番が含まれる質問 → その型番の仕様書 OR その型番を含む納品書だけ
        if detected_models:
            model_pref = detected_models[0]
            and_clauses.append(
                {
                    "orAll": [
                        {"equals": {"key": "modelNumber", "value": model_pref}},
                        {"equals": {"key": "models", "value": model_pref}},
                    ]
                }
            )
            logger.info(f"orders scope: detected models={detected_models}")

        # 県名が含まれる質問 → その県の納品書 OR 製品仕様書(県不問)
        if detected_prefs:
            pref_filter = (
                {"equals": {"key": "prefecture", "value": detected_prefs[0]}}
                if len(detected_prefs) == 1
                else {"in": {"key": "prefecture", "value": detected_prefs}}
            )
            and_clauses.append(
                {
                    "orAll": [
                        pref_filter,
                        {"equals": {"key": "documentType", "value": "product_manual"}},
                    ]
                }
            )
            logger.info(f"orders scope: detected prefectures={detected_prefs}")

        if len(and_clauses) > 1:
            kb_filter = {"andAll": and_clauses}
            logger.info(f"orders dynamic filter={kb_filter}")
    if kb_filter:
        session_state["knowledgeBaseConfigurations"] = [
            {
                "knowledgeBaseId": KNOWLEDGE_BASE_ID,
                "retrievalConfiguration": {
                    "vectorSearchConfiguration": {
                        "filter": kb_filter,
                        "numberOfResults": 5,
                    }
                },
            }
        ]

    invoke_params = dict(
        agentId=target_agent_id,
        agentAliasId=target_agent_alias,
        sessionId=session_id,
        inputText=input_text,
        enableTrace=True,
    )
    if session_state:
        invoke_params["sessionState"] = session_state

    # Bedrock Agent を呼び出す
    try:
        response = bedrock_agent_runtime.invoke_agent(**invoke_params)
    except ClientError as e:
        logger.error(f"Bedrock Agent error: {e}")
        return _response(502, {"error": "AI エージェントの呼び出しに失敗しました"})

    # ストリーミングレスポンスを処理
    full_response = ""
    source_citations = []

    try:
        for stream_event in response["completion"]:
            if "chunk" in stream_event:
                chunk = stream_event["chunk"]
                if "bytes" in chunk:
                    full_response += chunk["bytes"].decode("utf-8")
            if "trace" in stream_event:
                trace = stream_event["trace"].get("trace", {})
                _extract_citations(trace, source_citations)
    except Exception as e:
        logger.error(f"Stream processing error: {e}", exc_info=True)
        if not full_response:
            return _response(502, {"error": "レスポンスの処理中にエラーが発生しました"})

    unique_citations = _filter_citations_by_response(
        _deduplicate_citations(source_citations), full_response
    )
    # personnel スコープ: 質問文に特定の人名がある場合はその人物の引用のみに絞り込む
    if search_scope == "personnel":
        unique_citations = _filter_personnel_by_query_name(unique_citations, message)

    # 以降の処理 (suggestions 生成 / DDB 保存) は並列化し、API GW 29s を超えそうなら
    # suggestions をスキップしてとにかくレスポンスを返す
    deadline_remaining = 0
    try:
        deadline_remaining = (context.get_remaining_time_in_millis() / 1000.0) if context else 99
    except Exception:
        deadline_remaining = 99

    now = datetime.now(timezone.utc).isoformat()
    ttl = int(time.time()) + 90 * 24 * 3600

    suggestions = []
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as pool:
        # DDB 保存は並列で fire-and-forget チェーンを崩さずに待つ
        f_conv = pool.submit(_save_conversation, user_id, conversation_id, session_id, title, now, ttl)
        f_user = pool.submit(_save_message, conversation_id, "user", message, now, ttl)
        f_assist = pool.submit(_save_message, conversation_id, "assistant", full_response, now, ttl, unique_citations)
        # 残り時間が 8s 以上ある場合のみ suggestions を生成
        f_sug = None
        if deadline_remaining > 8:
            f_sug = pool.submit(_generate_suggestions, message, full_response)
        # DDB は軽いので 2s だけ待つ
        for f in (f_conv, f_user, f_assist):
            try:
                f.result(timeout=2.5)
            except Exception as e:
                logger.warning(f"DDB save delayed/failed: {e}")
        # suggestions は余裕中のてそれとる以内で取得
        if f_sug is not None:
            try:
                budget = max(2.0, deadline_remaining - 4)
                suggestions = f_sug.result(timeout=budget) or []
            except Exception as e:
                logger.warning(f"suggestions skipped: {e}")
                suggestions = []

    return _response(200, {
        "response": full_response,
        "sessionId": session_id,
        "conversationId": conversation_id,
        "sources": unique_citations,
        "suggestions": suggestions,
        "timestamp": now,
    })


def _generate_suggestions(message, response_text):
    """会話の続きとして想定される質問候補3つを生成"""
    prompt = f"""以下の会話に基づき、ユーザーが次に聞きそうな自然な質問を3つ日本語で提案してください。
JSON配列のみ返してください（説明文不要）。例: ["質問1", "質問2", "質問3"]

ユーザーの質問: {message[:200]}
AIの回答（要約）: {response_text[:400]}"""

    try:
        resp = bedrock_runtime.invoke_model(
            modelId=SUGGESTION_MODEL_ID,
            body=json.dumps({
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 300,
                "messages": [{"role": "user", "content": prompt}],
            }),
        )
        result = json.loads(resp["body"].read())
        text = result["content"][0]["text"].strip()
        # JSON配列部分を抽出
        start = text.find("[")
        end = text.rfind("]") + 1
        if start >= 0 and end > start:
            suggestions = json.loads(text[start:end])
            if isinstance(suggestions, list):
                return [str(s) for s in suggestions[:3]]
    except Exception as e:
        logger.warning(f"Failed to generate suggestions: {e}")
    return []


def _detect_prefectures(text: str):
    """質問テキストに含まれる都道府県名を検出して返す"""
    if not text:
        return []
    found = []
    for pref in PREFECTURES:
        if pref in text:
            found.append(pref)
            continue
        # 「県」「府」「都」「道」を取った略称でもマッチさせる
        short = pref[:-1] if pref[-1] in "県府都道" else pref
        if short and short != pref and short in text:
            found.append(pref)
    # 重複排除 (順序維持)
    return list(dict.fromkeys(found))


_MODEL_RE = re.compile(r"\b([A-Da-d])\s*[-\u30fc\uff0d]?\s*(\d{2,4})\b")

def _detect_model_numbers(text: str):
    """質問テキストから型番 (A-100, b200 など) を検出し 「A-100」形式に正規化"""
    if not text:
        return []
    found = []
    for m in _MODEL_RE.finditer(text):
        found.append(f"{m.group(1).upper()}-{m.group(2)}")
    return list(dict.fromkeys(found))


def handle_get_document_url(event):
    """S3 オブジェクトの presigned URL を返す (PDF・PPTX 表示用)"""
    qs = event.get("queryStringParameters") or {}
    key = (qs.get("key") or "").strip()
    if not key:
        return _response(400, {"error": "key is required"})
    # 安全策: バケット内ファイルキーのみ許可 (バケット名や s3:// を含まない)
    if key.startswith("s3://") or "://" in key or key.startswith("/"):
        return _response(400, {"error": "invalid key"})
    # personnel/ 配下の .pdf リクエストは元資料 .pptx に差し替えて presign
    serve_key = _resolve_personnel_pptx(key)
    # 一覧で表示されたファイル名そのものをDLファイル名として使う
    download_name = serve_key.split("/")[-1]
    # RFC 5987 形式で日本語ファイル名にも対応
    try:
        ascii_name = download_name.encode("ascii").decode("ascii")
        disposition = f'attachment; filename="{ascii_name}"'
    except UnicodeEncodeError:
        from urllib.parse import quote
        disposition = f"attachment; filename*=UTF-8''{quote(download_name)}"
    try:
        url = s3.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": DOCUMENT_BUCKET,
                "Key": serve_key,
                "ResponseContentDisposition": disposition,
            },
            ExpiresIn=300,
        )
        return _response(200, {"url": url, "key": serve_key, "fileName": download_name, "expiresIn": 300})
    except ClientError as e:
        logger.error(f"presign error: {e}")
        return _response(500, {"error": "presigned URL の発行に失敗しました"})


def _resolve_personnel_pptx(key: str) -> str:
    """personnel/<base>.{md,pdf} を pptx-source/<original>.pptx に解決する。

    処理順:
      1. key が personnel/ 以外ならそのまま
      2. サイドカー <key>.metadata.json を読み sourcePptx を取得 → pptx-source/<sourcePptx>
      3. サイドカーがない場合は同名 basename の .pptx を personnel/ → pptx-source/ の順で探す
      4. 見つからなければ元の key を返す
    """
    if not key.startswith("personnel/"):
        return key
    if not key.lower().endswith((".md", ".pdf")):
        return key
    # 1) sidecar metadata
    try:
        sidecar = s3.get_object(Bucket=DOCUMENT_BUCKET, Key=key + ".metadata.json")
        meta = json.loads(sidecar["Body"].read().decode("utf-8"))
        source_pptx = (meta.get("metadataAttributes") or {}).get("sourcePptx")
        if source_pptx:
            cand = f"pptx-source/{source_pptx}"
            try:
                s3.head_object(Bucket=DOCUMENT_BUCKET, Key=cand)
                return cand
            except ClientError:
                pass
    except ClientError:
        pass
    # 2) basename match
    base_name = key.rsplit("/", 1)[1].rsplit(".", 1)[0]
    for cand in (f"personnel/{base_name}.pptx", f"pptx-source/{base_name}.pptx"):
        try:
            s3.head_object(Bucket=DOCUMENT_BUCKET, Key=cand)
            return cand
        except ClientError:
            continue
    return key


def _extract_citations(trace, citations):
    """トレースから引用情報を抽出する"""
    if "orchestrationTrace" in trace:
        orch = trace["orchestrationTrace"]
        if "observation" in orch:
            obs = orch["observation"]
            if "knowledgeBaseLookupOutput" in obs:
                refs = obs["knowledgeBaseLookupOutput"].get("retrievedReferences", [])
                for ref in refs:
                    location = ref.get("location", {})
                    s3_location = location.get("s3Location", {})
                    uri = s3_location.get("uri", "")
                    file_name = uri.split("/")[-1] if uri else "不明なファイル"
                    metadata = ref.get("metadata", {}) or {}
                    person_name = metadata.get("personName") or ""
                    source_pptx = metadata.get("sourcePptx") or ""
                    is_personnel = uri.startswith("s3://") and "/personnel/" in uri
                    # personnel/<base>.{md,pdf} は 表示上 sourcePptx または 同名.pptx に差し替える
                    if is_personnel and source_pptx:
                        file_name = source_pptx
                    elif is_personnel and file_name.lower().endswith(".pdf"):
                        file_name = file_name[:-4] + ".pptx"
                    elif is_personnel and file_name.lower().endswith(".md"):
                        file_name = file_name[:-3] + ".pptx"
                    content = ref.get("content", {}).get("text", "")
                    score = ref.get("score", 0)
                    page_number = metadata.get("x-amz-bedrock-kb-source-uri-page-number", "")
                    citations.append({
                        "fileName": file_name,
                        "uri": uri,
                        "content": content[:500],
                        "score": round(score, 3),
                        "pageNumber": page_number,
                        "personName": person_name,
                        "sourcePptx": source_pptx,
                    })


def _deduplicate_citations(citations):
    """ファイル名 (拡張子を除いた基底名) 単位で重複排除し、最高スコアの 1 件だけ残す。

    DeliveryNote では同一案件に対し delivery_NN.pdf と delivery_NN.json (構造化
    サイドカー) が両方インデックスされているため、両者を同一文書として扱う。
    最大 5 件まで返す。
    """
    seen = {}
    for c in citations:
        fname = c.get("fileName", "") or ""
        # 拡張子を除いた基底名で正規化 (delivery_04.json と delivery_04.pdf を同一視)
        key = fname.rsplit(".", 1)[0] if "." in fname else fname
        prev = seen.get(key)
        if prev is None or c["score"] > prev["score"]:
            seen[key] = c
        elif c["score"] == prev["score"] and fname.lower().endswith(".pdf") and not prev.get("fileName", "").lower().endswith(".pdf"):
            # 同スコアなら .pdf を優先 (表示・DL 用)
            seen[key] = c
    return sorted(seen.values(), key=lambda x: x["score"], reverse=True)[:5]


def _filter_citations_by_response(citations, response_text: str):
    """回答本文に出てこない引用は除外する (スコープ間干渉防止)。

    判定ルール (上から順に適用):
      1. ファイル名基底 (拡張子除く) そのものが本文に出ていれば残す
      2. manual_X-NNN.pdf : 型番 X-NNN が本文に出ていれば残す、なければドロップ
      3. 「××マニュアル/規程/規則/手順書」系 : 接尾辞を除いたキーワード
         (またはその先頭 2ー4 文字) が本文に出ていれば残す
      4. delivery_NN.* (納品書) : content 中のトークンが 3 件以上本文と一致したら残す
      5. その他 : content トークンが 4 件以上本文と一致したら残す
    フィルタで空になった場合は先頭 1 件だけフォールバックとして返す。
    """
    if not response_text or not citations:
        return citations
    text = response_text
    text_no_sep = re.sub(r"[\s\u30fc\uff0d\-_]", "", text)
    kept = []
    for c in citations:
        fname = c.get("fileName", "") or ""
        base = fname.rsplit(".", 1)[0] if "." in fname else fname

        # 1. ファイル名基底そのもの
        if base and base in text:
            kept.append(c)
            continue

        # 2. manual_X-NNN.pdf の型番マニュアル
        mm = re.match(r"^manual[_\- ]+([A-Za-z])\s*[-\u30fc\uff0d_]?\s*(\d{2,4})", base, re.IGNORECASE)
        if mm:
            model_norm = f"{mm.group(1).upper()}-{mm.group(2)}"
            model_compact = f"{mm.group(1).upper()}{mm.group(2)}"
            if model_norm in text or model_compact in text_no_sep:
                kept.append(c)
            continue  # 型番マニュアルで本文に出てこないものはドロップ

        # 3. 「××マニュアル/規程/規則/手順書/規定」系
        kw = re.sub(r"(マニュアル|手順書|規程|規則|規定|説明書|ガイド)$", "", base)
        if kw and kw != base:
            if kw in text:
                kept.append(c)
                continue
            head = kw[: min(4, len(kw))]
            if len(head) >= 2 and head in text:
                kept.append(c)
                continue
            continue  # マニュアル系でキーワード不一致はドロップ

        # 4. delivery_NN 系 (納品書)
        if base.lower().startswith("delivery"):
            content = c.get("content", "") or ""
            tokens = re.findall(r"[\u4e00-\u9fff\u30a0-\u30ffA-Za-z0-9]{2,}", content)
            hits = sum(1 for t in tokens[:30] if t in text)
            if hits >= 3:
                kept.append(c)
            continue

        # 5. その他 (人物ファイル等)
        content = c.get("content", "") or ""
        tokens = re.findall(r"[\u4e00-\u9fff\u30a0-\u30ffA-Za-z0-9]{2,}", content)
        hits = sum(1 for t in tokens[:30] if t in text)
        if hits >= 4:
            kept.append(c)
    return kept if kept else citations[:1]


# 人事ファイル名パターン (例: AE_伊藤直樹.md / Technical_Lead_中村海理.md / 佐藤南.md)
# personnel/ 配下のキャッシュ済み人名集合 (basename の末尾 token = 氏名)
_PERSONNEL_NAMES_CACHE: list = []


def _list_personnel_names() -> list:
    """personnel/*.md.metadata.json から personName 一覧を取得 (cold-start cache)"""
    global _PERSONNEL_NAMES_CACHE
    if _PERSONNEL_NAMES_CACHE:
        return _PERSONNEL_NAMES_CACHE
    names: set = set()
    try:
        token = None
        while True:
            kwargs = {"Bucket": DOCUMENT_BUCKET, "Prefix": "personnel/"}
            if token:
                kwargs["ContinuationToken"] = token
            resp = s3.list_objects_v2(**kwargs)
            for obj in resp.get("Contents", []) or []:
                k = obj["Key"]
                if not k.endswith(".md.metadata.json"):
                    continue
                try:
                    body = s3.get_object(Bucket=DOCUMENT_BUCKET, Key=k)["Body"].read()
                    meta = json.loads(body.decode("utf-8"))
                    person = (meta.get("metadataAttributes") or {}).get("personName")
                    if person:
                        names.add(person)
                except Exception:
                    continue
            if not resp.get("IsTruncated"):
                break
            token = resp.get("NextContinuationToken")
    except ClientError as e:
        logger.warning(f"_list_personnel_names: {e}")
    _PERSONNEL_NAMES_CACHE = sorted(names, key=len, reverse=True)
    return _PERSONNEL_NAMES_CACHE


def _detect_person_names(query: str) -> list:
    """質問文に含まれる既知の社員氏名を返す。"""
    if not query:
        return []
    hits = []
    for name in _list_personnel_names():
        if name and name in query:
            hits.append(name)
    return hits


_KANJI_NAME_RE = re.compile(r"[\u4e00-\u9fff々]{2,8}")


def _extract_name_candidates_from_citation(citation):
    """引用 (citation) から人名候補を抽出する。
    1) personName メタデータ
    2) ファイル名内の漢字 2〜8 文字トークン (CV_TL_川井康夫 など)
    """
    cands = []
    p = (citation.get("personName") or "").strip()
    if p:
        cands.append(p)
    fname = citation.get("fileName") or ""
    # 区切り文字でトークン化
    tokens = re.split(r"[_\.\-\s\[\]【】（）()／/\\]+", fname)
    for tok in tokens:
        if _KANJI_NAME_RE.fullmatch(tok or ""):
            cands.append(tok)
    return cands


def _filter_personnel_by_query_name(citations, query: str):
    """質問文に特定の社員名が含まれる場合、その人物の引用のみに絞る。

    1) S3 sidecar の personName キャッシュにヒットする名前
    2) (フォールバック) 引用ファイル名から抽出した漢字名のうち、クエリに含まれるもの
    どちらか一方でも検出できればその名前で絞り込み、検出できなければ全件を返す。
    """
    if not citations:
        return citations
    detected = set(_detect_person_names(query))

    citations_with_cands = []
    for c in citations:
        citations_with_cands.append((_extract_name_candidates_from_citation(c), c))

    # フォールバック: 引用ファイル名の名前候補のうちクエリに含まれるものを追加検出
    if not detected:
        for cands, _ in citations_with_cands:
            for cand in cands:
                if cand and cand in query:
                    detected.add(cand)

    if not detected:
        return citations

    filtered = []
    for cands, c in citations_with_cands:
        fname = c.get("fileName") or ""
        matched = False
        for n in detected:
            if n in fname:
                matched = True
                break
            if any(n == cn or n in cn or cn in n for cn in cands):
                matched = True
                break
        if matched:
            filtered.append(c)
    return filtered if filtered else citations[:1]


def _save_conversation(user_id, conversation_id, session_id, title, now, ttl):
    table = dynamodb.Table(CONVERSATIONS_TABLE)
    try:
        table.put_item(Item={
            "userId": user_id,
            "conversationId": conversation_id,
            "sessionId": session_id,
            "title": title,
            "updatedAt": now,
            "createdAt": now,
            "ttl": ttl,
        })
    except ClientError as e:
        logger.error(f"DynamoDB put_item error (conversation): {e}")


def _save_message(conversation_id, role, content, timestamp, ttl, citations=None):
    table = dynamodb.Table(MESSAGES_TABLE)
    try:
        item = {
            "conversationId": conversation_id,
            "messageId": str(uuid.uuid4()),
            "role": role,
            "content": content,
            "timestamp": timestamp,
            "ttl": ttl,
        }
        if citations:
            item["citations"] = citations
        table.put_item(Item=item)
    except ClientError as e:
        logger.error(f"DynamoDB put_item error (message): {e}")


def handle_get_conversations(user_id):
    table = dynamodb.Table(CONVERSATIONS_TABLE)
    try:
        response = table.query(
            KeyConditionExpression=boto3.dynamodb.conditions.Key("userId").eq(user_id),
            IndexName="UserUpdatedAtIndex",
            ScanIndexForward=False,
            Limit=50,
        )
        return _response(200, {"conversations": response.get("Items", [])})
    except ClientError as e:
        logger.error(f"DynamoDB query error: {e}")
        return _response(500, {"error": "会話履歴の取得に失敗しました"})


def handle_get_messages(user_id, conversation_id):
    if not conversation_id:
        return _response(400, {"error": "conversationId is required"})
    table = dynamodb.Table(MESSAGES_TABLE)
    try:
        response = table.query(
            KeyConditionExpression=boto3.dynamodb.conditions.Key("conversationId").eq(conversation_id),
            ScanIndexForward=True,
        )
        items = response.get("Items", [])
        # range_key が messageId(UUID) のため timestamp でソートし直して返す
        items.sort(key=lambda m: m.get("timestamp", ""))
        return _response(200, {"messages": items})
    except ClientError as e:
        logger.error(f"DynamoDB query error: {e}")
        return _response(500, {"error": "メッセージの取得に失敗しました"})


def handle_delete_conversation(user_id, conversation_id):
    if not conversation_id:
        return _response(400, {"error": "conversationId is required"})
    conv_table = dynamodb.Table(CONVERSATIONS_TABLE)
    try:
        conv_table.delete_item(Key={"userId": user_id, "conversationId": conversation_id})
        return _response(200, {"message": "会話を削除しました"})
    except ClientError as e:
        logger.error(f"DynamoDB delete_item error: {e}")
        return _response(500, {"error": "会話の削除に失敗しました"})


def _response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Authorization,Content-Type",
        },
        "body": json.dumps(body, ensure_ascii=False, default=str),
    }

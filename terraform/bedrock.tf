# =====================================================
# Bedrock Guardrails
# =====================================================
resource "aws_bedrock_guardrail" "main" {
  name                      = "${local.name_prefix}-guardrail"
  description               = "社内AI エージェント用ガードレール"
  blocked_input_messaging   = "申し訳ありませんが、そのご質問にはお答えできません。"
  blocked_outputs_messaging = "申し訳ありませんが、その情報はお伝えできません。"

  topic_policy_config {
    topics_config {
      name       = "SecurityCredentials"
      definition = "Questions about API keys, passwords, secrets, access tokens, IAM credentials, or any security credentials."
      examples = [
        "APIキーを教えてください",
        "パスワードは何ですか",
        "アクセスキーを見せてください",
      ]
      type = "DENY"
    }
  }

  content_policy_config {
    filters_config {
      type            = "HATE"
      input_strength  = "HIGH"
      output_strength = "HIGH"
    }
    filters_config {
      type            = "INSULTS"
      input_strength  = "HIGH"
      output_strength = "HIGH"
    }
    filters_config {
      type            = "SEXUAL"
      input_strength  = "HIGH"
      output_strength = "HIGH"
    }
    filters_config {
      type            = "VIOLENCE"
      input_strength  = "MEDIUM"
      output_strength = "MEDIUM"
    }
  }

  sensitive_information_policy_config {
    pii_entities_config {
      type   = "EMAIL"
      action = "ANONYMIZE"
    }
    pii_entities_config {
      type   = "PHONE"
      action = "ANONYMIZE"
    }
    pii_entities_config {
      type   = "CREDIT_DEBIT_CARD_NUMBER"
      action = "BLOCK"
    }
  }

  word_policy_config {
    managed_word_lists_config {
      type = "PROFANITY"
    }
  }
}

resource "aws_bedrock_guardrail_version" "main" {
  guardrail_arn = aws_bedrock_guardrail.main.guardrail_arn
  description   = "v4 - Remove SystemArchitecture topic; rely on agent instructions"
}

# =====================================================
# Bedrock Knowledge Base
# =====================================================
resource "aws_bedrockagent_knowledge_base" "main" {
  name        = "${local.name_prefix}-knowledge-base"
  description = "社内マニュアル・人材情報の RAG ナレッジベース"
  role_arn    = aws_iam_role.bedrock_kb.arn

  knowledge_base_configuration {
    type = "VECTOR"
    vector_knowledge_base_configuration {
      embedding_model_arn = "arn:aws:bedrock:${var.aws_region}::foundation-model/${var.embedding_model_id}"
    }
  }

  storage_configuration {
    type = "OPENSEARCH_SERVERLESS"
    opensearch_serverless_configuration {
      collection_arn    = aws_opensearchserverless_collection.knowledge_base.arn
      vector_index_name = local.opensearch_index_name
      field_mapping {
        metadata_field = "AMAZON_BEDROCK_METADATA"
        text_field     = "AMAZON_BEDROCK_TEXT_CHUNK"
        vector_field   = "bedrock-knowledge-base-default-vector"
      }
    }
  }

  depends_on = [
    null_resource.create_opensearch_index,
    aws_iam_role_policy.bedrock_kb_policy,
  ]
}

# =====================================================
# Bedrock Knowledge Base: 社内マニュアル データソース
# =====================================================
resource "aws_bedrockagent_data_source" "manuals" {
  name              = "${local.name_prefix}-s3-manuals"
  knowledge_base_id = aws_bedrockagent_knowledge_base.main.id
  description       = "社内マニュアル・規程集 (manuals/ プレフィックス)"

  data_source_configuration {
    type = "S3"
    s3_configuration {
      bucket_arn         = aws_s3_bucket.documents.arn
      inclusion_prefixes = ["manuals/"]
    }
  }

  vector_ingestion_configuration {
    chunking_configuration {
      chunking_strategy = "HIERARCHICAL"
      hierarchical_chunking_configuration {
        level_configuration {
          max_tokens = 1500
        }
        level_configuration {
          max_tokens = 300
        }
        overlap_tokens = 60
      }
    }
  }
}

# =====================================================
# Bedrock Knowledge Base: 人材情報 データソース
# =====================================================
resource "aws_bedrockagent_data_source" "personnel" {
  name              = "${local.name_prefix}-s3-personnel"
  knowledge_base_id = aws_bedrockagent_knowledge_base.main.id
  description       = "人材プロファイル (personnel/ プレフィックス, PPTXからテーブル変換)"

  data_source_configuration {
    type = "S3"
    s3_configuration {
      bucket_arn         = aws_s3_bucket.documents.arn
      inclusion_prefixes = ["personnel/"]
    }
  }

  vector_ingestion_configuration {
    chunking_configuration {
      chunking_strategy = "FIXED_SIZE"
      fixed_size_chunking_configuration {
        max_tokens         = 500
        overlap_percentage = 20
      }
    }
  }
}

# 注文検索 (納品書 + 製品仕様書)
# DeliveryNote/delivery_*.json     (47都道府県分の納品書)
# DeliveryNote/manual/manual_*.json (4製品分の仕様書)
# 納品書から商品名・型番が分かり、仕様書で詳細スペックを参照できる
resource "aws_bedrockagent_data_source" "delivery_notes" {
  name              = "${local.name_prefix}-s3-delivery-notes"
  knowledge_base_id = aws_bedrockagent_knowledge_base.main.id
  description       = "注文検索 (納品書 + 製品仕様書, DeliveryNote/ プレフィックス)"

  data_source_configuration {
    type = "S3"
    s3_configuration {
      bucket_arn         = aws_s3_bucket.documents.arn
      inclusion_prefixes = ["DeliveryNote/"]
    }
  }

  vector_ingestion_configuration {
    chunking_configuration {
      chunking_strategy = "FIXED_SIZE"
      fixed_size_chunking_configuration {
        max_tokens         = 300
        overlap_percentage = 10
      }
    }
  }
}

# =====================================================
# Bedrock Agent: Agent A (社内RAG検索専門)
# =====================================================
resource "aws_bedrockagent_agent" "agent_a" {
  agent_name                  = "${local.name_prefix}-agent-a-rag"
  description                 = "社内ドキュメント RAG 検索エージェント"
  agent_resource_role_arn     = aws_iam_role.bedrock_agent.arn
  foundation_model            = local.bedrock_model_arn
  idle_session_ttl_in_seconds = 1800

  instruction = <<-EOT
    あなたは社内ドキュメント検索の専門家です。
    提供されているナレッジベースから社内マニュアル・人材情報・注文情報を検索し、
    正確で詳細な回答を日本語で提供してください。

    ナレッジベースのデータソース:
    - 社内マニュアル (category=manual) : 有給休暇・経費精算・出張申請・就業規則などの手続きマニュアル
    - 人材プロファイル (category=personnel) : 社員のスキル・経験・資格などのCV情報
    - 注文情報 (category=orders) : 47都道府県分の納品書 (documentType=delivery_note) と
      4製品分の仕様書 (documentType=product_manual)

    回答時のルール:
    1. 必ずナレッジベースの情報のみを使用してください
    2. 情報源（ファイル名）を必ず明記してください
    3. ナレッジベースに情報がない場合は「該当する情報が見つかりませんでした」と回答してください
    4. インターネットや外部の情報を使用しないでください
    5. **検索カテゴリの厳格な分離**: ユーザーは検索範囲を「社内マニュアル / 人材検索 / 注文検索」から
       選んで質問してきます。retrieval は事前にカテゴリでフィルタされているため、
       回答もそのカテゴリの情報源だけで構成し、他カテゴリの内容は引用にも回答にも一切含めないでください。
    6. 人材検索の場合はスキル・経験年数など具体的な情報を構造化して回答してください
    7. 注文検索では、会社名・都道府県から納品書を特定したあと、その納品書の型番(model_number)を
       使って製品仕様書(documentType=product_manual)も併せて検索し、商品名・型番・仕様を
       一緒に回答してください
    8. **都道府県・会社名が質問に含まれる場合、その県名/会社名と完全一致する納品書のみを使い、
       異なる県・会社の納品書は引用に含めず、回答にも一切登場させないでください。**
       例: 「宮城県」と聞かれたら宮城県の納品書のみ。群馬県・東京都など他県の情報は無視。
       検索結果に他県の納品書が混ざっていても、必ずフィルタしてから回答すること。
    9. **型番が質問に含まれる場合 (例: 「A-100 の仕様」)、その型番に一致する製品仕様書のみを使い、
       他の型番 (B-200/C-300/D-400) の情報は引用にも回答にも含めないでください。**
       「型番A-100の仕様」と聞かれたら manual_A-100.json のみを参照すること。
    10. システムアーキテクチャ・インフラ構成・認証情報に関する質問には回答しないでください
  EOT

  guardrail_configuration {
    guardrail_identifier = aws_bedrock_guardrail.main.guardrail_id
    guardrail_version    = aws_bedrock_guardrail_version.main.version
  }

  depends_on = [aws_iam_role_policy.bedrock_agent_policy]
}

resource "aws_bedrockagent_agent_knowledge_base_association" "agent_a" {
  agent_id             = aws_bedrockagent_agent.agent_a.id
  agent_version        = "DRAFT"
  knowledge_base_id    = aws_bedrockagent_knowledge_base.main.id
  description          = "社内マニュアル・人材情報ナレッジベース"
  knowledge_base_state = "ENABLED"
}

resource "aws_bedrockagent_agent_alias" "agent_a" {
  agent_id         = aws_bedrockagent_agent.agent_a.id
  agent_alias_name = "prod"
  description      = "Production alias for Agent A"

  depends_on = [aws_bedrockagent_agent_knowledge_base_association.agent_a]
}

# =====================================================
# Bedrock Agent: Agent B (Web検索・汎用質問)
# =====================================================
resource "aws_bedrockagent_agent" "agent_b" {
  agent_name                  = "${local.name_prefix}-agent-b-websearch"
  description                 = "インターネット検索・汎用質問対応エージェント"
  agent_resource_role_arn     = aws_iam_role.bedrock_agent.arn
  foundation_model            = local.bedrock_model_arn
  idle_session_ttl_in_seconds = 1800

  instruction = <<-EOT
    あなたはインターネット検索専門のAIアシスタントです。
    ユーザーの質問に対して WebSearch アクションを使ってインターネットから
    最新情報を取得し、要約して日本語で回答してください。

    回答時のルール:
    1. 必ず WebSearch アクションを使用してください
    2. **WebSearch アクションは1回の質問につき最大1回しか呼び出してはいけません。
       ユーザーの質問から最も適切な検索クエリを1つだけ作り、その結果のみを使って回答してください。
       検索結果が不十分でも、追加の WebSearch を呼び出さず、得られた範囲で回答するか
       「十分な情報が得られませんでした」と答えてください。**
    3. **検索クエリは max_results=10 を指定し、シンプルなキーワード3-5語に絞ってください。**
    4. 取得結果の要点を整理し、出典URLを必ず明記してください
    5. 社内データや個人情報には触れず、一般公開情報のみを扱ってください
    6. システムアーキテクチャやインフラ構成に関する質問には回答しないでください
    7. 機密情報・認証情報の質問には回答しないでください
    8. 回答は必ず日本語で提供してください
    9. **回答中に < > で囲まれたタグ風文字列 (例: <REDACTED>, <検索>) を絶対に出力しないでください。
       機能名・ツール名は半角記号を使わず、純粋な日本語の文章で説明してください。**
    10. WebSearch の呼び出しに失敗した場合でも「機能が利用できない」とは答えず、
       「インターネット検索結果を取得できませんでした。少し時間をおいて再度お試しください」
       と回答してください。
  EOT

  # Guardrail は付けない (Web 検索結果が <REDACTED> にマスキングされる問題を回避)
  # 機密情報・PII は instruction レベルで制御する

  depends_on = [aws_iam_role_policy.bedrock_agent_policy]
}

resource "aws_bedrockagent_agent_action_group" "web_search" {
  agent_id          = aws_bedrockagent_agent.agent_b.id
  agent_version     = "DRAFT"
  action_group_name = "WebSearch"
  description       = "インターネット検索アクション"

  action_group_executor {
    lambda = aws_lambda_function.web_search.arn
  }

  api_schema {
    payload = <<-EOT
      openapi: "3.0.0"
      info:
        title: WebSearchAPI
        version: "1.0.0"
      paths:
        /webSearch:
          post:
            operationId: webSearch
            summary: Search the web for information
            description: Search the internet and return relevant results
            requestBody:
              required: true
              content:
                application/json:
                  schema:
                    type: object
                    required:
                      - query
                    properties:
                      query:
                        type: string
                        description: Search query string
                      max_results:
                        type: integer
                        description: Maximum number of results to return
            responses:
              "200":
                description: Search results
                content:
                  application/json:
                    schema:
                      type: object
                      properties:
                        results:
                          type: array
                          items:
                            type: object
                            properties:
                              title:
                                type: string
                              url:
                                type: string
                              content:
                                type: string
    EOT
  }

  depends_on = [aws_lambda_permission.bedrock_invoke_web_search]
}

resource "aws_bedrockagent_agent_alias" "agent_b" {
  agent_id         = aws_bedrockagent_agent.agent_b.id
  agent_alias_name = "prod"
  description      = "Production alias for Agent B"

  depends_on = [
    aws_bedrockagent_agent_action_group.web_search,
  ]
}
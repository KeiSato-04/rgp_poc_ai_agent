# =====================================================
# Lambda: ソースコードのアーカイブ
# =====================================================
data "archive_file" "chat_handler" {
  type        = "zip"
  source_dir  = "${local.lambda_src_dir}/chat_handler"
  output_path = "${path.module}/.lambda_builds/chat_handler.zip"
}

data "archive_file" "document_manager" {
  type        = "zip"
  source_dir  = "${local.lambda_src_dir}/document_manager"
  output_path = "${path.module}/.lambda_builds/document_manager.zip"
}

data "archive_file" "kb_sync" {
  type        = "zip"
  source_dir  = "${local.lambda_src_dir}/kb_sync"
  output_path = "${path.module}/.lambda_builds/kb_sync.zip"
}

data "archive_file" "web_search" {
  type        = "zip"
  source_dir  = "${local.lambda_src_dir}/web_search"
  output_path = "${path.module}/.lambda_builds/web_search.zip"
}

data "archive_file" "notification_handler" {
  type        = "zip"
  source_dir  = "${local.lambda_src_dir}/notification_handler"
  output_path = "${path.module}/.lambda_builds/notification_handler.zip"
}

data "archive_file" "manual_metadata" {
  type        = "zip"
  source_dir  = "${local.lambda_src_dir}/manual_metadata"
  output_path = "${path.module}/.lambda_builds/manual_metadata.zip"
}

data "archive_file" "delivery_metadata" {
  type        = "zip"
  source_dir  = "${local.lambda_src_dir}/delivery_metadata"
  output_path = "${path.module}/.lambda_builds/delivery_metadata.zip"
}

# python-pptx ライブラリを事前インストール (Terraform apply 前に pip install が必要)
# Lambda は Linux x86_64 / Python 3.12 で動作するため、ホストOS (Windows) で
# そのまま pip install すると lxml の C 拡張 (etree.so) が含まれない問題が発生する。
# --platform manylinux2014_x86_64 --only-binary=:all: で Linux 用 wheel を取得する。
resource "null_resource" "install_pptx_deps" {
  triggers = {
    requirements = fileexists("${local.lambda_src_dir}/pptx_processor/requirements.txt") ? filemd5("${local.lambda_src_dir}/pptx_processor/requirements.txt") : "none"
    # 強制再ビルド用 (依存関係の整合性問題を解消するためのバージョン)
    rebuild_version = "v2-linux-platform"
  }

  # 既存の Windows ビルドの lxml / Pillow / xlsxwriter / python_pptx を消してから再インストール
  provisioner "local-exec" {
    interpreter = ["PowerShell", "-Command"]
    command     = <<-EOT
      $ErrorActionPreference = 'Stop'
      Set-Location "${local.lambda_src_dir}/pptx_processor"
      Get-ChildItem -Directory | Where-Object {
        $_.Name -match '^(lxml|PIL|pillow|python_pptx|pptx|xlsxwriter|typing_extensions|bin)' -or
        $_.Name -match '\.dist-info$'
      } | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
      pip install -r requirements.txt -t . --quiet --upgrade `
        --platform manylinux2014_x86_64 `
        --python-version 3.12 `
        --only-binary=:all: `
        --implementation cp
    EOT
  }
}

data "archive_file" "pptx_processor" {
  type        = "zip"
  source_dir  = "${local.lambda_src_dir}/pptx_processor"
  output_path = "${path.module}/.lambda_builds/pptx_processor.zip"
  depends_on  = [null_resource.install_pptx_deps]
}

# =====================================================
# CloudWatch: Lambda ロググループ
# =====================================================
resource "aws_cloudwatch_log_group" "chat_handler" {
  name              = "/aws/lambda/${local.name_prefix}-chat-handler"
  retention_in_days = 30
}

resource "aws_cloudwatch_log_group" "document_manager" {
  name              = "/aws/lambda/${local.name_prefix}-document-manager"
  retention_in_days = 30
}

resource "aws_cloudwatch_log_group" "kb_sync" {
  name              = "/aws/lambda/${local.name_prefix}-kb-sync"
  retention_in_days = 30
}

resource "aws_cloudwatch_log_group" "web_search" {
  name              = "/aws/lambda/${local.name_prefix}-web-search"
  retention_in_days = 30
}

resource "aws_cloudwatch_log_group" "pptx_processor" {
  name              = "/aws/lambda/${local.name_prefix}-pptx-processor"
  retention_in_days = 30
}

resource "aws_cloudwatch_log_group" "notification_handler" {
  name              = "/aws/lambda/${local.name_prefix}-notification-handler"
  retention_in_days = 30
}

resource "aws_cloudwatch_log_group" "manual_metadata" {
  name              = "/aws/lambda/${local.name_prefix}-manual-metadata"
  retention_in_days = 30
}

resource "aws_cloudwatch_log_group" "delivery_metadata" {
  name              = "/aws/lambda/${local.name_prefix}-delivery-metadata"
  retention_in_days = 30
}

# =====================================================
# Lambda: Chat Handler (メイン会話処理)
# =====================================================
resource "aws_lambda_function" "chat_handler" {
  function_name    = "${local.name_prefix}-chat-handler"
  description      = "Bedrock Agent を呼び出す会話ハンドラー"
  filename         = data.archive_file.chat_handler.output_path
  source_code_hash = data.archive_file.chat_handler.output_base64sha256
  handler          = "index.lambda_handler"
  runtime          = "python3.12"
  role             = aws_iam_role.lambda_chat.arn
  # API Gateway HTTP API は 30 秒で切断するため、それより手前で必ず終わるようにする
  timeout          = 29
  memory_size      = 512

  vpc_config {
    subnet_ids         = [aws_subnet.private_internal.id]
    security_group_ids = [aws_security_group.lambda_internal.id]
  }

  environment {
    variables = {
      AGENT_A_ID                = aws_bedrockagent_agent.agent_a.id
      AGENT_A_ALIAS_ID          = aws_bedrockagent_agent_alias.agent_a.agent_alias_id
      AGENT_B_ID                = aws_bedrockagent_agent.agent_b.id
      AGENT_B_ALIAS_ID          = aws_bedrockagent_agent_alias.agent_b.agent_alias_id
      CONVERSATIONS_TABLE       = aws_dynamodb_table.conversations.name
      MESSAGES_TABLE            = aws_dynamodb_table.messages.name
      AWS_REGION_NAME           = var.aws_region
      KNOWLEDGE_BASE_ID         = aws_bedrockagent_knowledge_base.main.id
      DOCUMENT_BUCKET           = aws_s3_bucket.documents.bucket
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.chat_handler,
    aws_iam_role_policy_attachment.lambda_chat_basic,
    aws_vpc_endpoint.bedrock_agent_runtime,
    aws_vpc_endpoint.bedrock_runtime,
    aws_vpc_endpoint.dynamodb,
    aws_vpc_endpoint.logs,
  ]
}


resource "aws_lambda_function" "document_manager" {
  function_name    = "${local.name_prefix}-document-manager"
  description      = "社内ドキュメントの CRUD と KB 同期"
  filename         = data.archive_file.document_manager.output_path
  source_code_hash = data.archive_file.document_manager.output_base64sha256
  handler          = "index.lambda_handler"
  runtime          = "python3.12"
  role             = aws_iam_role.lambda_document.arn
  timeout          = 60
  memory_size      = 256

  vpc_config {
    subnet_ids         = [aws_subnet.private_internal.id]
    security_group_ids = [aws_security_group.lambda_internal.id]
  }

  environment {
    variables = {
      DOCUMENT_BUCKET          = aws_s3_bucket.documents.bucket
      KNOWLEDGE_BASE_ID        = aws_bedrockagent_knowledge_base.main.id
      MANUAL_DATA_SOURCE_ID    = aws_bedrockagent_data_source.manuals.data_source_id
      PERSONNEL_DATA_SOURCE_ID = aws_bedrockagent_data_source.personnel.data_source_id
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.document_manager,
    aws_iam_role_policy_attachment.lambda_document_basic,
    aws_vpc_endpoint.bedrock_agent,
    aws_vpc_endpoint.s3,
    aws_vpc_endpoint.logs,
  ]
}

# =====================================================
# Lambda: KB Sync (S3 イベントトリガー)
# =====================================================
resource "aws_lambda_function" "kb_sync" {
  function_name    = "${local.name_prefix}-kb-sync"
  description      = "S3 変更時に Knowledge Base を自動同期"
  filename         = data.archive_file.kb_sync.output_path
  source_code_hash = data.archive_file.kb_sync.output_base64sha256
  handler          = "index.lambda_handler"
  runtime          = "python3.12"
  role             = aws_iam_role.lambda_kb_sync.arn
  timeout          = 60
  memory_size      = 128

  vpc_config {
    subnet_ids         = [aws_subnet.private_internal.id]
    security_group_ids = [aws_security_group.lambda_internal.id]
  }

  environment {
    variables = {
      KNOWLEDGE_BASE_ID        = aws_bedrockagent_knowledge_base.main.id
      MANUAL_DATA_SOURCE_ID    = aws_bedrockagent_data_source.manuals.data_source_id
      PERSONNEL_DATA_SOURCE_ID = aws_bedrockagent_data_source.personnel.data_source_id
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.kb_sync,
    aws_iam_role_policy_attachment.lambda_kb_sync_basic,
    aws_vpc_endpoint.bedrock_agent,
    aws_vpc_endpoint.s3,
    aws_vpc_endpoint.logs,
  ]
}

# =====================================================
# Lambda: Web Search (Agent B アクショングループ)
# =====================================================
resource "aws_lambda_function" "web_search" {
  function_name    = "${local.name_prefix}-web-search"
  description      = "Tavily API を使用した Web 検索"
  filename         = data.archive_file.web_search.output_path
  source_code_hash = data.archive_file.web_search.output_base64sha256
  handler          = "index.lambda_handler"
  runtime          = "python3.12"
  role             = aws_iam_role.lambda_web_search.arn
  timeout          = 25
  memory_size      = 256

  vpc_config {
    subnet_ids         = [aws_subnet.private_nat.id]
    security_group_ids = [aws_security_group.lambda_websearch.id]
  }

  environment {
    variables = {
      TAVILY_API_KEY     = var.tavily_api_key
      SEARXNG_INSTANCES  = "http://searxng.${local.name_prefix}.local:8080"
      WEB_SEARCH_TIMEOUT = "12"
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.web_search,
    aws_iam_role_policy_attachment.lambda_web_search_basic,
    aws_nat_gateway.main,
  ]
}

# =====================================================
# Lambda: パーミッション
# =====================================================

# API Gateway → Chat Handler
resource "aws_lambda_permission" "api_chat" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.chat_handler.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.main.execution_arn}/*/*"
}

# API Gateway → Document Manager
resource "aws_lambda_permission" "api_document" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.document_manager.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.main.execution_arn}/*/*"
}

# S3 → KB Sync
resource "aws_lambda_permission" "kb_sync_s3" {
  statement_id  = "AllowS3Invoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.kb_sync.function_name
  principal     = "s3.amazonaws.com"
  source_arn    = aws_s3_bucket.documents.arn
}

# Bedrock Agent → Web Search
resource "aws_lambda_permission" "bedrock_invoke_web_search" {
  statement_id  = "AllowBedrockAgentInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.web_search.function_name
  principal     = "bedrock.amazonaws.com"
  source_arn    = "arn:aws:bedrock:${var.aws_region}:${local.account_id}:agent/${aws_bedrockagent_agent.agent_b.id}"
}

# S3 (pptx-source/) → PPTX Processor
resource "aws_lambda_permission" "pptx_processor_s3" {
  statement_id  = "AllowS3InvokePptxProcessor"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.pptx_processor.function_name
  principal     = "s3.amazonaws.com"
  source_arn    = aws_s3_bucket.documents.arn
}

# API Gateway → Notification Handler
resource "aws_lambda_permission" "api_notification" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.notification_handler.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.main.execution_arn}/*/*"
}

# =====================================================
# Lambda: Notification Handler (メール/Slack/Teams通知)
# =====================================================
resource "aws_lambda_function" "notification_handler" {
  function_name    = "${local.name_prefix}-notification-handler"
  description      = "メール(SES)・Slack・Teams への通知送信"
  filename         = data.archive_file.notification_handler.output_path
  source_code_hash = data.archive_file.notification_handler.output_base64sha256
  handler          = "index.lambda_handler"
  runtime          = "python3.12"
  role             = aws_iam_role.lambda_notification.arn
  timeout          = 30
  memory_size      = 128

  vpc_config {
    subnet_ids         = [aws_subnet.private_nat.id]
    security_group_ids = [aws_security_group.lambda_websearch.id]
  }

  environment {
    variables = {
      AWS_REGION_NAME = var.aws_region
      SES_FROM_EMAIL  = "kei.sato@regrit-p.com"
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.notification_handler,
    aws_iam_role_policy_attachment.lambda_notification_basic,
    aws_nat_gateway.main,
  ]
}

# =====================================================
# Lambda: PPTX Processor (PPTXをMarkdownテーブルに変換)
# =====================================================
resource "aws_lambda_function" "pptx_processor" {
  function_name    = "${local.name_prefix}-pptx-processor"
  description      = "PPTXファイルを人材プロファイルMarkdownテーブルに変換しKBに同期"
  filename         = data.archive_file.pptx_processor.output_path
  source_code_hash = data.archive_file.pptx_processor.output_base64sha256
  handler          = "index.lambda_handler"
  runtime          = "python3.12"
  role             = aws_iam_role.lambda_pptx_processor.arn
  timeout          = 120
  memory_size      = 512

  vpc_config {
    subnet_ids         = [aws_subnet.private_internal.id]
    security_group_ids = [aws_security_group.lambda_internal.id]
  }

  environment {
    variables = {
      DOCUMENT_BUCKET          = aws_s3_bucket.documents.bucket
      KNOWLEDGE_BASE_ID        = aws_bedrockagent_knowledge_base.main.id
      PERSONNEL_DATA_SOURCE_ID = aws_bedrockagent_data_source.personnel.data_source_id
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.pptx_processor,
    aws_iam_role_policy_attachment.lambda_pptx_processor_basic,
    aws_vpc_endpoint.bedrock_agent,
    aws_vpc_endpoint.s3,
    aws_vpc_endpoint.logs,
  ]
}

# =====================================================
# Lambda: Manual Metadata Generator
# manuals/ への PUT を契機に <key>.metadata.json を自動生成し ingestion を起動
# =====================================================
resource "aws_lambda_function" "manual_metadata" {
  function_name    = "${local.name_prefix}-manual-metadata"
  description      = "manuals/ への PUT を契機に Bedrock KB 用メタデータを自動生成"
  filename         = data.archive_file.manual_metadata.output_path
  source_code_hash = data.archive_file.manual_metadata.output_base64sha256
  handler          = "index.lambda_handler"
  runtime          = "python3.12"
  role             = aws_iam_role.lambda_manual_metadata.arn
  timeout          = 30
  memory_size      = 128

  environment {
    variables = {
      KNOWLEDGE_BASE_ID     = aws_bedrockagent_knowledge_base.main.id
      MANUAL_DATA_SOURCE_ID = aws_bedrockagent_data_source.manuals.data_source_id
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.manual_metadata,
    aws_iam_role_policy_attachment.lambda_manual_metadata_basic,
  ]
}

resource "aws_lambda_permission" "manual_metadata_s3" {
  statement_id  = "AllowS3InvokeManualMetadata"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.manual_metadata.function_name
  principal     = "s3.amazonaws.com"
  source_arn    = aws_s3_bucket.documents.arn
}

# =====================================================
# Lambda: Delivery Metadata Generator
# DeliveryNote/ への PUT を契機に <key>.metadata.json を自動生成し ingestion を起動
# =====================================================
resource "aws_lambda_function" "delivery_metadata" {
  function_name    = "${local.name_prefix}-delivery-metadata"
  description      = "DeliveryNote/ への PUT を契機に Bedrock KB 用メタデータを自動生成"
  filename         = data.archive_file.delivery_metadata.output_path
  source_code_hash = data.archive_file.delivery_metadata.output_base64sha256
  handler          = "index.lambda_handler"
  runtime          = "python3.12"
  role             = aws_iam_role.lambda_delivery_metadata.arn
  timeout          = 30
  memory_size      = 128

  environment {
    variables = {
      KNOWLEDGE_BASE_ID       = aws_bedrockagent_knowledge_base.main.id
      DELIVERY_DATA_SOURCE_ID = aws_bedrockagent_data_source.delivery_notes.data_source_id
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.delivery_metadata,
    aws_iam_role_policy_attachment.lambda_delivery_metadata_basic,
  ]
}

resource "aws_lambda_permission" "delivery_metadata_s3" {
  statement_id  = "AllowS3InvokeDeliveryMetadata"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.delivery_metadata.function_name
  principal     = "s3.amazonaws.com"
  source_arn    = aws_s3_bucket.documents.arn
}


# =====================================================
# Chat Handler Warmup Schedule (cold-start mitigation)
# =====================================================
resource "aws_cloudwatch_event_rule" "chat_handler_warmup" {
  name                = "${local.name_prefix}-chat-handler-warmup"
  description         = "Keep chat_handler warm by pinging every 4 minutes"
  schedule_expression = "rate(4 minutes)"
}

resource "aws_cloudwatch_event_target" "chat_handler_warmup" {
  rule      = aws_cloudwatch_event_rule.chat_handler_warmup.name
  target_id = "chat-handler-warmup"
  arn       = aws_lambda_function.chat_handler.arn
  input     = jsonencode({ warmup = true })
}

resource "aws_lambda_permission" "chat_handler_warmup" {
  statement_id  = "AllowEventBridgeInvokeWarmup"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.chat_handler.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.chat_handler_warmup.arn
}

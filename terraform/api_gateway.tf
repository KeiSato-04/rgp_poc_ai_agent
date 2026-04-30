# =====================================================
# API Gateway: HTTP API
# =====================================================
resource "aws_apigatewayv2_api" "main" {
  name          = "${local.name_prefix}-api"
  protocol_type = "HTTP"
  description   = "AI Agent バックエンド API"

  cors_configuration {
    allow_headers = ["Authorization", "Content-Type", "X-Amz-Date", "X-Api-Key"]
    allow_methods = ["GET", "POST", "PUT", "DELETE", "OPTIONS"]
    allow_origins = [
      "https://${var.domain_name}",
      "http://localhost:5173",
    ]
    expose_headers   = ["Content-Type"]
    allow_credentials = true
    max_age          = 3600
  }
}

# =====================================================
# API Gateway: Lambda インテグレーション
# =====================================================
resource "aws_apigatewayv2_integration" "chat" {
  api_id                 = aws_apigatewayv2_api.main.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.chat_handler.invoke_arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 29000
}

resource "aws_apigatewayv2_integration" "document" {
  api_id                 = aws_apigatewayv2_api.main.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.document_manager.invoke_arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 29000
}

resource "aws_apigatewayv2_integration" "notification" {
  api_id                 = aws_apigatewayv2_api.main.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.notification_handler.invoke_arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 29000
}

# =====================================================
# API Gateway: ルート定義
# =====================================================

# チャット (POST /api/chat)
resource "aws_apigatewayv2_route" "chat" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "POST /api/chat"
  target    = "integrations/${aws_apigatewayv2_integration.chat.id}"
}

# 会話履歴取得
resource "aws_apigatewayv2_route" "conversations_get" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "GET /api/conversations"
  target    = "integrations/${aws_apigatewayv2_integration.chat.id}"
}

resource "aws_apigatewayv2_route" "conversation_messages_get" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "GET /api/conversations/{conversationId}/messages"
  target    = "integrations/${aws_apigatewayv2_integration.chat.id}"
}

resource "aws_apigatewayv2_route" "conversation_delete" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "DELETE /api/conversations/{conversationId}"
  target    = "integrations/${aws_apigatewayv2_integration.chat.id}"
}

# 通知
resource "aws_apigatewayv2_route" "notify_post" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "POST /api/notify"
  target    = "integrations/${aws_apigatewayv2_integration.notification.id}"
}

# 通知: メール検証 (SES verify-email-identity)
resource "aws_apigatewayv2_route" "notify_verify_post" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "POST /api/notify-verify"
  target    = "integrations/${aws_apigatewayv2_integration.notification.id}"
}

resource "aws_apigatewayv2_route" "notify_verify_get" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "GET /api/notify-verify"
  target    = "integrations/${aws_apigatewayv2_integration.notification.id}"
}

# ドキュメント管理
resource "aws_apigatewayv2_route" "documents_get" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "GET /api/documents"
  target    = "integrations/${aws_apigatewayv2_integration.document.id}"
}

resource "aws_apigatewayv2_route" "documents_post" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "POST /api/documents"
  target    = "integrations/${aws_apigatewayv2_integration.document.id}"
}

resource "aws_apigatewayv2_route" "documents_delete" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "DELETE /api/documents/{fileName}"
  target    = "integrations/${aws_apigatewayv2_integration.document.id}"
}

# 引用ドキュメントの presigned URL 取得 (chat_handler が処理)
resource "aws_apigatewayv2_route" "documents_url_get" {
  api_id    = aws_apigatewayv2_api.main.id
  route_key = "GET /api/documents/url"
  target    = "integrations/${aws_apigatewayv2_integration.chat.id}"
}

# =====================================================
# API Gateway: ステージ (prod)
# =====================================================
resource "aws_apigatewayv2_stage" "main" {
  api_id      = aws_apigatewayv2_api.main.id
  name        = "prod"
  auto_deploy = true

  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.api_gateway.arn
    format = jsonencode({
      requestId      = "$context.requestId"
      sourceIp       = "$context.identity.sourceIp"
      requestTime    = "$context.requestTime"
      protocol       = "$context.protocol"
      httpMethod     = "$context.httpMethod"
      resourcePath   = "$context.resourcePath"
      routeKey       = "$context.routeKey"
      status         = "$context.status"
      responseLength = "$context.responseLength"
      integrationError = "$context.integrationErrorMessage"
    })
  }

  default_route_settings {
    throttling_burst_limit = 100
    throttling_rate_limit  = 50
  }
}

resource "aws_cloudwatch_log_group" "api_gateway" {
  name              = "/aws/apigateway/${local.name_prefix}-api"
  retention_in_days = 30
}

# =====================================================
# DynamoDB: 会話履歴テーブル
# =====================================================
resource "aws_dynamodb_table" "conversations" {
  name         = "${local.name_prefix}-conversations"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "userId"
  range_key    = "conversationId"

  attribute {
    name = "userId"
    type = "S"
  }

  attribute {
    name = "conversationId"
    type = "S"
  }

  attribute {
    name = "updatedAt"
    type = "S"
  }

  # GSI: ユーザーの最新会話を取得
  global_secondary_index {
    name            = "UserUpdatedAtIndex"
    hash_key        = "userId"
    range_key       = "updatedAt"
    projection_type = "ALL"
  }

  # TTL: 90日後に自動削除
  ttl {
    attribute_name = "ttl"
    enabled        = true
  }

  server_side_encryption {
    enabled = true
  }

  point_in_time_recovery {
    enabled = true
  }
}

# =====================================================
# DynamoDB: メッセージテーブル
# =====================================================
resource "aws_dynamodb_table" "messages" {
  name         = "${local.name_prefix}-messages"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "conversationId"
  range_key    = "messageId"

  attribute {
    name = "conversationId"
    type = "S"
  }

  attribute {
    name = "messageId"
    type = "S"
  }

  ttl {
    attribute_name = "ttl"
    enabled        = true
  }

  server_side_encryption {
    enabled = true
  }
}

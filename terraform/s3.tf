# =====================================================
# S3: フロントエンド静的ホスティングバケット
# =====================================================
resource "random_id" "bucket_suffix" {
  byte_length = 4
}

resource "aws_s3_bucket" "frontend" {
  bucket = "${local.name_prefix}-frontend-${random_id.bucket_suffix.hex}"
}

resource "aws_s3_bucket_public_access_block" "frontend" {
  bucket                  = aws_s3_bucket.frontend.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "frontend" {
  bucket = aws_s3_bucket.frontend.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "frontend" {
  bucket = aws_s3_bucket.frontend.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# CloudFront OAC 用バケットポリシー
resource "aws_s3_bucket_policy" "frontend" {
  bucket = aws_s3_bucket.frontend.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "AllowCloudFrontOAC"
        Effect = "Allow"
        Principal = {
          Service = "cloudfront.amazonaws.com"
        }
        Action   = "s3:GetObject"
        Resource = "${aws_s3_bucket.frontend.arn}/*"
        Condition = {
          StringEquals = {
            "AWS:SourceArn" = aws_cloudfront_distribution.main.arn
          }
        }
      }
    ]
  })
  depends_on = [aws_cloudfront_distribution.main]
}

# =====================================================
# S3: ドキュメント (Knowledge Base ソース) バケット
# プレフィックス構成:
#   manuals/      - 社内マニュアル検索用 (PDF, Word, Text)
#   personnel/    - 人材検索用 (PPTXからテーブル化したMarkdown)
#   pptx-source/  - 処理前の生PPTXファイル置き場 (KBには取り込まない)
# =====================================================
resource "aws_s3_bucket" "documents" {
  bucket = "sato-agent-study-document"
}

resource "aws_s3_bucket_public_access_block" "documents" {
  bucket                  = aws_s3_bucket.documents.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "documents" {
  bucket = aws_s3_bucket.documents.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "documents" {
  bucket = aws_s3_bucket.documents.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "aws:kms"
    }
  }
}

# ドキュメントバケットのライフサイクル (削除済みバージョン自動クリーン)
resource "aws_s3_bucket_lifecycle_configuration" "documents" {
  bucket = aws_s3_bucket.documents.id
  rule {
    id     = "expire-noncurrent-versions"
    status = "Enabled"
    filter {}
    noncurrent_version_expiration {
      noncurrent_days = 90
    }
  }
}

# S3 イベント通知
# ・manuals/   → kb_sync (社内マニュアルデータソースを再同期)
# ・personnel/ → kb_sync (人材データソースを再同期)
# ・pptx-source/ → pptx_processor (PPTX → Markdownテーブル化)
resource "aws_s3_bucket_notification" "documents" {
  bucket = aws_s3_bucket.documents.id

  # 社内マニュアル変更 → KB同期
  lambda_function {
    lambda_function_arn = aws_lambda_function.kb_sync.arn
    events              = ["s3:ObjectRemoved:*"]
    filter_prefix       = "manuals/"
  }

  # マニュアル PUT → メタデータ自動生成 (PDF, DOCX, TXT, MD など)
  # ※ .metadata.json 自身はハンドラ内でスキップしループ防止
  lambda_function {
    lambda_function_arn = aws_lambda_function.manual_metadata.arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "manuals/"
  }

  # 人材情報変更 → KB同期
  lambda_function {
    lambda_function_arn = aws_lambda_function.kb_sync.arn
    events              = ["s3:ObjectCreated:*", "s3:ObjectRemoved:*"]
    filter_prefix       = "personnel/"
  }

  # 生PPTXアップロード → PPTX処理Lambda
  lambda_function {
    lambda_function_arn = aws_lambda_function.pptx_processor.arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "pptx-source/"
    filter_suffix       = ".pptx"
  }

  # DeliveryNote/ PUT → メタデータ自動生成 + KB再同期
  # ※ .metadata.json 自身はハンドラ内でスキップしループ防止
  lambda_function {
    lambda_function_arn = aws_lambda_function.delivery_metadata.arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "DeliveryNote/"
  }

  depends_on = [
    aws_lambda_permission.kb_sync_s3,
    aws_lambda_permission.pptx_processor_s3,
    aws_lambda_permission.manual_metadata_s3,
    aws_lambda_permission.delivery_metadata_s3,
  ]
}

# =====================================================
# S3: Lambda コード / Action Schema バケット
# =====================================================
resource "aws_s3_bucket" "lambda_artifacts" {
  bucket = "${local.name_prefix}-lambda-artifacts-${random_id.bucket_suffix.hex}"
}

resource "aws_s3_bucket_public_access_block" "lambda_artifacts" {
  bucket                  = aws_s3_bucket.lambda_artifacts.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "lambda_artifacts" {
  bucket = aws_s3_bucket.lambda_artifacts.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# Bedrock Action Group 用 OpenAPI スキーマを S3 にアップロード
resource "aws_s3_object" "web_search_schema" {
  bucket       = aws_s3_bucket.lambda_artifacts.id
  key          = "action_schemas/web_search.json"
  content_type = "application/json"
  content = jsonencode({
    openapi = "3.0.0"
    info = {
      title       = "WebSearchAPI"
      description = "Web search API for external information retrieval"
      version     = "1.0.0"
    }
    paths = {
      "/search" = {
        post = {
          operationId = "webSearch"
          summary     = "Search the web for information"
          description = "Search the internet and return relevant results"
          requestBody = {
            required = true
            content = {
              "application/json" = {
                schema = {
                  type = "object"
                  properties = {
                    query = {
                      type        = "string"
                      description = "Search query string"
                    }
                    max_results = {
                      type        = "integer"
                      description = "Maximum number of results to return (default: 5)"
                    }
                  }
                  required = ["query"]
                }
              }
            }
          }
          responses = {
            "200" = {
              description = "Search results"
              content = {
                "application/json" = {
                  schema = {
                    type = "object"
                    properties = {
                      results = {
                        type = "array"
                        items = {
                          type = "object"
                          properties = {
                            title   = { type = "string", description = "Result title" }
                            url     = { type = "string", description = "Result URL" }
                            content = { type = "string", description = "Result content snippet" }
                          }
                        }
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    }
  })
}

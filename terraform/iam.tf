# =====================================================
# IAM: Lambda 実行ロール (Chat Handler)
# =====================================================
resource "aws_iam_role" "lambda_chat" {
  name = "${local.name_prefix}-lambda-chat-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_chat_basic" {
  role       = aws_iam_role.lambda_chat.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

resource "aws_iam_role_policy" "lambda_chat_policy" {
  name = "${local.name_prefix}-lambda-chat-policy"
  role = aws_iam_role.lambda_chat.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "BedrockAgentRuntime"
        Effect = "Allow"
        Action = [
          "bedrock:InvokeAgent",
          "bedrock:InvokeModel",
          "bedrock:InvokeModelWithResponseStream",
          "bedrock-agent-runtime:InvokeAgent",
          "bedrock-agent-runtime:Retrieve",
          "bedrock-agent-runtime:RetrieveAndGenerate",
        ]
        Resource = "*"
      },
      {
        Sid    = "DynamoDB"
        Effect = "Allow"
        Action = [
          "dynamodb:PutItem",
          "dynamodb:GetItem",
          "dynamodb:UpdateItem",
          "dynamodb:DeleteItem",
          "dynamodb:Query",
          "dynamodb:Scan",
        ]
        Resource = [
          aws_dynamodb_table.conversations.arn,
          "${aws_dynamodb_table.conversations.arn}/index/*",
          aws_dynamodb_table.messages.arn,
        ]
      },
      {
        Sid    = "S3PresignDocuments"
        Effect = "Allow"
        Action = ["s3:GetObject"]
        Resource = "${aws_s3_bucket.documents.arn}/*"
      },
      {
        Sid      = "S3ListDocumentsBucket"
        Effect   = "Allow"
        Action   = ["s3:ListBucket"]
        Resource = aws_s3_bucket.documents.arn
      }
    ]
  })
}

# =====================================================
# IAM: Lambda 実行ロール (Document Manager)
# =====================================================
resource "aws_iam_role" "lambda_document" {
  name = "${local.name_prefix}-lambda-document-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_document_basic" {
  role       = aws_iam_role.lambda_document.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

resource "aws_iam_role_policy" "lambda_document_policy" {
  name = "${local.name_prefix}-lambda-document-policy"
  role = aws_iam_role.lambda_document.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "S3Documents"
        Effect = "Allow"
        Action = [
          "s3:PutObject",
          "s3:GetObject",
          "s3:DeleteObject",
          "s3:ListBucket",
        ]
        Resource = [
          aws_s3_bucket.documents.arn,
          "${aws_s3_bucket.documents.arn}/*",
        ]
      },
      {
        Sid    = "BedrockKBSync"
        Effect = "Allow"
        Action = [
          "bedrock:StartIngestionJob",
          "bedrock-agent:StartIngestionJob",
          "bedrock-agent:ListIngestionJobs",
          "bedrock-agent:GetIngestionJob",
        ]
        Resource = "*"
      }
    ]
  })
}

# =====================================================
# IAM: Lambda 実行ロール (KB Sync)
# =====================================================
resource "aws_iam_role" "lambda_kb_sync" {
  name = "${local.name_prefix}-lambda-kb-sync-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_kb_sync_basic" {
  role       = aws_iam_role.lambda_kb_sync.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

resource "aws_iam_role_policy" "lambda_kb_sync_policy" {
  name = "${local.name_prefix}-lambda-kb-sync-policy"
  role = aws_iam_role.lambda_kb_sync.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "BedrockKBSync"
        Effect = "Allow"
        Action = [
          "bedrock:StartIngestionJob",
          "bedrock-agent:StartIngestionJob",
          "bedrock-agent:ListIngestionJobs",
          "bedrock-agent:GetIngestionJob",
        ]
        Resource = "*"
      },
      {
        Sid    = "S3Read"
        Effect = "Allow"
        Action = ["s3:GetObject", "s3:ListBucket"]
        Resource = [
          aws_s3_bucket.documents.arn,
          "${aws_s3_bucket.documents.arn}/*",
        ]
      }
    ]
  })
}

# =====================================================
# IAM: Lambda 実行ロール (Web Search - Agent B 用)
# =====================================================
resource "aws_iam_role" "lambda_web_search" {
  name = "${local.name_prefix}-lambda-web-search-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_web_search_basic" {
  role       = aws_iam_role.lambda_web_search.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

# =====================================================
# IAM: Bedrock Agent ロール (Supervisor / Sub-agents)
# =====================================================
resource "aws_iam_role" "bedrock_agent" {
  name = "${local.name_prefix}-bedrock-agent-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "bedrock.amazonaws.com" }
      Condition = {
        StringEquals = {
          "aws:SourceAccount" = local.account_id
        }
      }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "bedrock_agent_full_access" {
  role       = aws_iam_role.bedrock_agent.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonBedrockFullAccess"
}

resource "aws_iam_role_policy" "bedrock_agent_policy" {
  name = "${local.name_prefix}-bedrock-agent-policy"
  role = aws_iam_role.bedrock_agent.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "InvokeModel"
        Effect = "Allow"
        Action = [
          "bedrock:InvokeModel",
          "bedrock:InvokeModelWithResponseStream",
        ]
        Resource = [
          "arn:aws:bedrock:${var.aws_region}::foundation-model/*",
          "arn:aws:bedrock:*::foundation-model/*",
          "arn:aws:bedrock:${var.aws_region}:${local.account_id}:inference-profile/*",
        ]
      },
      {
        Sid    = "KnowledgeBase"
        Effect = "Allow"
        Action = [
          "bedrock:Retrieve",
          "bedrock:RetrieveAndGenerate",
          "bedrock-agent:Retrieve",
        ]
        Resource = "*"
      },
      {
        Sid    = "InvokeLambda"
        Effect = "Allow"
        Action = ["lambda:InvokeFunction"]
        Resource = [
          aws_lambda_function.web_search.arn,
        ]
      },
      {
        Sid    = "Guardrail"
        Effect = "Allow"
        Action = ["bedrock:ApplyGuardrail"]
        Resource = "*"
      }
    ]
  })
}

# =====================================================
# IAM: Bedrock Knowledge Base ロール
# =====================================================
resource "aws_iam_role" "bedrock_kb" {
  name = "${local.name_prefix}-bedrock-kb-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action    = "sts:AssumeRole"
        Effect    = "Allow"
        Principal = { Service = "bedrock.amazonaws.com" }
        Condition = {
          StringEquals = {
            "aws:SourceAccount" = local.account_id
          }
        }
      },
      {
        # Allow SSO admin role to assume this role for OpenSearch index creation
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          AWS = "arn:aws:iam::${local.account_id}:role/aws-reserved/sso.amazonaws.com/ap-northeast-1/AWSReservedSSO_AdministratorAccess_e4e723c788d03787"
        }
      }
    ]
  })
}

resource "aws_iam_role_policy" "bedrock_kb_policy" {
  name = "${local.name_prefix}-bedrock-kb-policy"
  role = aws_iam_role.bedrock_kb.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "EmbeddingModel"
        Effect = "Allow"
        Action = [
          "bedrock:InvokeModel",
          "bedrock:InvokeModelWithResponseStream",
        ]
        Resource = "arn:aws:bedrock:${var.aws_region}::foundation-model/${var.embedding_model_id}"
      },
      {
        Sid    = "S3Access"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:ListBucket",
        ]
        Resource = [
          aws_s3_bucket.documents.arn,
          "${aws_s3_bucket.documents.arn}/*",
        ]
      },
      {
        Sid    = "OpenSearchServerless"
        Effect = "Allow"
        Action = [
          "aoss:APIAccessAll",
        ]
        Resource = aws_opensearchserverless_collection.knowledge_base.arn
      }
    ]
  })
}

# =====================================================
# IAM: Lambda 実行ロール (PPTX Processor)
# =====================================================
resource "aws_iam_role" "lambda_pptx_processor" {
  name = "${local.name_prefix}-lambda-pptx-processor-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_pptx_processor_basic" {
  role       = aws_iam_role.lambda_pptx_processor.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

# =====================================================
# IAM: Lambda 実行ロール (Notification Handler)
# =====================================================
resource "aws_iam_role" "lambda_notification" {
  name = "${local.name_prefix}-lambda-notification-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_notification_basic" {
  role       = aws_iam_role.lambda_notification.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

resource "aws_iam_role_policy" "lambda_notification_policy" {
  name = "${local.name_prefix}-lambda-notification-policy"
  role = aws_iam_role.lambda_notification.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "SESSend"
        Effect = "Allow"
        Action = [
          "ses:SendEmail",
          "ses:SendRawEmail",
          "ses:VerifyEmailIdentity",
          "ses:GetIdentityVerificationAttributes",
        ]
        Resource = "*"
      }
    ]
  })
}

resource "aws_iam_role_policy" "lambda_pptx_processor_policy" {
  name = "${local.name_prefix}-lambda-pptx-processor-policy"
  role = aws_iam_role.lambda_pptx_processor.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "S3ReadPptxSource"
        Effect = "Allow"
        Action = ["s3:GetObject", "s3:ListBucket"]
        Resource = [
          aws_s3_bucket.documents.arn,
          "${aws_s3_bucket.documents.arn}/pptx-source/*",
        ]
      },
      {
        Sid    = "S3WritePersonnel"
        Effect = "Allow"
        Action = ["s3:PutObject", "s3:DeleteObject"]
        Resource = "${aws_s3_bucket.documents.arn}/personnel/*"
      },
      {
        Sid    = "BedrockKBSync"
        Effect = "Allow"
        Action = [
          "bedrock:StartIngestionJob",
          "bedrock:ListIngestionJobs",
          "bedrock:GetIngestionJob",
          "bedrock-agent:StartIngestionJob",
          "bedrock-agent:ListIngestionJobs",
          "bedrock-agent:GetIngestionJob",
        ]
        Resource = "*"
      }
    ]
  })
}

# =====================================================
# IAM: Lambda 実行ロール (Manual Metadata Generator)
# manuals/ への PUT を契機に <key>.metadata.json を自動生成する Lambda 用
# =====================================================
resource "aws_iam_role" "lambda_manual_metadata" {
  name = "${local.name_prefix}-lambda-manual-metadata-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_manual_metadata_basic" {
  role       = aws_iam_role.lambda_manual_metadata.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "lambda_manual_metadata_policy" {
  name = "${local.name_prefix}-lambda-manual-metadata-policy"
  role = aws_iam_role.lambda_manual_metadata.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "S3ReadWriteManuals"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:HeadObject",
        ]
        Resource = "${aws_s3_bucket.documents.arn}/manuals/*"
      },
      {
        Sid      = "S3ListBucket"
        Effect   = "Allow"
        Action   = ["s3:ListBucket"]
        Resource = aws_s3_bucket.documents.arn
      },
      {
        Sid    = "BedrockKBIngest"
        Effect = "Allow"
        Action = [
          "bedrock:StartIngestionJob",
          "bedrock:ListIngestionJobs",
          "bedrock:GetIngestionJob",
          "bedrock-agent:StartIngestionJob",
          "bedrock-agent:ListIngestionJobs",
          "bedrock-agent:GetIngestionJob",
        ]
        Resource = "*"
      }
    ]
  })
}

# =====================================================
# IAM: Lambda 実行ロール (Delivery Metadata Generator)
# DeliveryNote/ への PUT を契機に <key>.metadata.json を自動生成する Lambda 用
# =====================================================
resource "aws_iam_role" "lambda_delivery_metadata" {
  name = "${local.name_prefix}-lambda-delivery-metadata-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_delivery_metadata_basic" {
  role       = aws_iam_role.lambda_delivery_metadata.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

resource "aws_iam_role_policy" "lambda_delivery_metadata_policy" {
  name = "${local.name_prefix}-lambda-delivery-metadata-policy"
  role = aws_iam_role.lambda_delivery_metadata.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "S3ReadWriteDeliveryNote"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:HeadObject",
        ]
        Resource = "${aws_s3_bucket.documents.arn}/DeliveryNote/*"
      },
      {
        Sid      = "S3ListBucket"
        Effect   = "Allow"
        Action   = ["s3:ListBucket"]
        Resource = aws_s3_bucket.documents.arn
      },
      {
        Sid    = "BedrockKBIngest"
        Effect = "Allow"
        Action = [
          "bedrock:StartIngestionJob",
          "bedrock:ListIngestionJobs",
          "bedrock:GetIngestionJob",
          "bedrock-agent:StartIngestionJob",
          "bedrock-agent:ListIngestionJobs",
          "bedrock-agent:GetIngestionJob",
        ]
        Resource = "*"
      }
    ]
  })
}

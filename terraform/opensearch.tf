# =====================================================
# OpenSearch Serverless: 暗号化ポリシー
# =====================================================
resource "aws_opensearchserverless_security_policy" "knowledge_base_encryption" {
  name        = "${local.name_prefix}-kb-encryption"
  type        = "encryption"
  description = "Encryption policy for Bedrock Knowledge Base"

  policy = jsonencode({
    Rules = [{
      ResourceType = "collection"
      Resource     = ["collection/${local.name_prefix}-kb"]
    }]
    AWSOwnedKey = true
  })
}

# =====================================================
# OpenSearch Serverless: ネットワークポリシー
# =====================================================
resource "aws_opensearchserverless_security_policy" "knowledge_base_network" {
  name        = "${local.name_prefix}-kb-network"
  type        = "network"
  description = "Network policy for Bedrock Knowledge Base"

  policy = jsonencode([{
    Rules = [
      {
        ResourceType = "collection"
        Resource     = ["collection/${local.name_prefix}-kb"]
      },
      {
        ResourceType = "dashboard"
        Resource     = ["collection/${local.name_prefix}-kb"]
      }
    ]
    AllowFromPublic = true
  }])
}

# =====================================================
# OpenSearch Serverless: コレクション
# =====================================================
resource "aws_opensearchserverless_collection" "knowledge_base" {
  name        = "${local.name_prefix}-kb"
  type        = "VECTORSEARCH"
  description = "Vector search collection for Bedrock Knowledge Base"

  depends_on = [
    aws_opensearchserverless_security_policy.knowledge_base_encryption,
    aws_opensearchserverless_security_policy.knowledge_base_network,
    aws_opensearchserverless_access_policy.knowledge_base,
  ]
}

# =====================================================
# OpenSearch Serverless: データアクセスポリシー
# =====================================================
resource "aws_opensearchserverless_access_policy" "knowledge_base" {
  name        = "${local.name_prefix}-kb-access"
  type        = "data"
  description = "Data access policy for Bedrock Knowledge Base"

  policy = jsonencode([
    {
      Rules = [
        {
          ResourceType = "index"
          Resource     = ["index/${local.name_prefix}-kb/*"]
          Permission   = ["aoss:*"]
        },
        {
          ResourceType = "collection"
          Resource     = ["collection/${local.name_prefix}-kb"]
          Permission   = ["aoss:*"]
        }
      ]
      Principal = [
        aws_iam_role.bedrock_kb.arn,
      ]
    }
  ])
}

# =====================================================
# OpenSearch Serverless: ベクターインデックス作成
# (Bedrock KB が必要とするインデックスを事前作成)
# =====================================================
resource "null_resource" "create_opensearch_index" {
  depends_on = [
    aws_opensearchserverless_collection.knowledge_base,
    aws_opensearchserverless_access_policy.knowledge_base,
  ]

  triggers = {
    collection_id = aws_opensearchserverless_collection.knowledge_base.id
    index_name    = local.opensearch_index_name
  }

  provisioner "local-exec" {
    command     = "python scripts/create_opensearch_index.py"
    working_dir = path.module
    environment = {
      COLLECTION_ENDPOINT = aws_opensearchserverless_collection.knowledge_base.collection_endpoint
      AWS_PROFILE         = "AWSStudy"
      AWS_DEFAULT_REGION  = var.aws_region
      INDEX_NAME          = local.opensearch_index_name
      ASSUME_ROLE_ARN     = aws_iam_role.bedrock_kb.arn
    }
  }
}

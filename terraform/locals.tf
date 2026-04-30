data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

locals {
  account_id  = data.aws_caller_identity.current.account_id
  name_prefix = var.project_name

  common_tags = {
    Owner       = var.owner_tag
    Project     = var.project_name
    Environment = "study"
    ManagedBy   = "Terraform"
  }

  # OpenSearch Serverless インデックス名 (Bedrock KB と一致させる)
  opensearch_index_name = "bedrock-kb-index"

  # Lambda ソースディレクトリ
  lambda_src_dir = "${path.module}/lambda_src"

  # フロントエンドビルドディレクトリ
  frontend_build_dir = "${path.module}/../frontend/dist"

  # Bedrock 推論プロファイル ARN (Claude Sonnet 4 / APAC クロスリージョン)
  # 注: claude-3-5-sonnet-20241022-v2 は Anthropic により Legacy 化され、30日以上未使用のアカウントは利用不可
  bedrock_model_arn = "arn:aws:bedrock:${var.aws_region}:${data.aws_caller_identity.current.account_id}:inference-profile/apac.anthropic.claude-sonnet-4-20250514-v1:0"
}

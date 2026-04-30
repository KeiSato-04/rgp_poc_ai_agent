variable "aws_region" {
  description = "AWSリージョン"
  type        = string
  default     = "ap-northeast-1"
}

variable "project_name" {
  description = "プロジェクト名 (リソース命名に使用)"
  type        = string
  default     = "ai-agent"
}

variable "domain_name" {
  description = "アプリケーションの完全ドメイン名"
  type        = string
  default     = "sato.study.rgp-lab.xyz"
}

variable "hosted_zone_name" {
  description = "Route53 ホストゾーン名"
  type        = string
  default     = "study.rgp-lab.xyz"
}

variable "owner_tag" {
  description = "オーナータグ (例: AI-STD-KEI-SATO)"
  type        = string
  default     = "AI-STD-KEI-SATO"
}

variable "bedrock_model_id" {
  description = "Bedrock Agents に使用するモデル ID"
  type        = string
  default     = "anthropic.claude-3-5-sonnet-20241022-v2:0"
}

variable "bedrock_model_arn" {
  description = "Bedrock Agents に使用するモデル ARN"
  type        = string
  default     = "apac.anthropic.claude-3-5-sonnet-20241022-v2:0"
}

variable "embedding_model_id" {
  description = "Knowledge Base 埋め込みモデル ID"
  type        = string
  default     = "amazon.titan-embed-text-v2:0"
}

variable "tavily_api_key" {
  description = "Tavily 検索 API キー (Agent B 用)"
  type        = string
  default     = ""
  sensitive   = true
}

variable "waf_allowed_ip_list" {
  description = "WAF で許可する IP アドレスリスト (空の場合は全許可)"
  type        = list(string)
  default     = []
}

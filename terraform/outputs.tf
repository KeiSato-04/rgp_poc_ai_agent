# =====================================================
# Outputs: デプロイ後の重要情報
# =====================================================

# CloudFront URL (エンドユーザーが使用するURL)
output "cloudfront_url" {
  description = "CloudFront ディストリビューション URL (カスタムドメイン)"
  value       = "https://${var.domain_name}"
}

output "cloudfront_domain" {
  description = "CloudFront のデフォルトドメイン名"
  value       = aws_cloudfront_distribution.main.domain_name
}

# Route53 ネームサーバー (既存ゾーンの参照)
output "route53_name_servers" {
  description = "Route53 ホストゾーンのネームサーバー"
  value       = data.aws_route53_zone.main.name_servers
}

output "route53_zone_id" {
  description = "Route53 ホストゾーン ID"
  value       = data.aws_route53_zone.main.zone_id
}

# API Gateway
output "api_endpoint" {
  description = "API Gateway エンドポイント"
  value       = "${aws_apigatewayv2_api.main.api_endpoint}/prod"
}

# S3 バケット名
output "frontend_bucket_name" {
  description = "フロントエンド S3 バケット名"
  value       = aws_s3_bucket.frontend.bucket
}

output "documents_bucket_name" {
  description = "ドキュメント S3 バケット名"
  value       = aws_s3_bucket.documents.bucket
}

# Bedrock リソース ID
output "knowledge_base_id" {
  description = "Bedrock Knowledge Base ID"
  value       = aws_bedrockagent_knowledge_base.main.id
}

output "manual_data_source_id" {
  description = "社内マニュアル Bedrock Data Source ID (manuals/ プレフィックス)"
  value       = aws_bedrockagent_data_source.manuals.data_source_id
}

output "personnel_data_source_id" {
  description = "人材情報 Bedrock Data Source ID (personnel/ プレフィックス)"
  value       = aws_bedrockagent_data_source.personnel.data_source_id
}

output "delivery_notes_data_source_id" {
  description = "注文検索 (納品書+仕様書) Bedrock Data Source ID (DeliveryNote/ プレフィックス)"
  value       = aws_bedrockagent_data_source.delivery_notes.data_source_id
}

output "agent_a_id" {
  description = "Agent A (RAG) ID"
  value       = aws_bedrockagent_agent.agent_a.id
}

output "agent_a_alias_id" {
  description = "Agent A (RAG) Alias ID"
  value       = aws_bedrockagent_agent_alias.agent_a.agent_alias_id
}

output "agent_b_id" {
  description = "Agent B (Web Search) ID"
  value       = aws_bedrockagent_agent.agent_b.id
}

output "agent_b_alias_id" {
  description = "Agent B (Web Search) Alias ID"
  value       = aws_bedrockagent_agent_alias.agent_b.agent_alias_id
}

output "guardrail_id" {
  description = "Bedrock Guardrail ID"
  value       = aws_bedrock_guardrail.main.guardrail_id
}

# フロントエンド設定ファイル用の一括出力
output "frontend_config" {
  description = "フロントエンド aws-config.js に貼り付ける設定値"
  value = {
    region          = var.aws_region
    apiEndpoint     = "${aws_apigatewayv2_api.main.api_endpoint}/prod"
    knowledgeBaseId = aws_bedrockagent_knowledge_base.main.id
  }
  sensitive = false
}

# デプロイ後の手順案内
output "next_steps" {
  description = "デプロイ後に実施すべき手順"
  value       = <<-EOT

    ========== デプロイ完了後の手順 ==========

    1. [必須] Route53 NS レコードの設定:
       rgp-lab.xyz のDNSプロバイダーで、以下のNSレコードを study.rgp-lab.xyz に設定してください:
       (上記の route53_name_servers の値を使用)

    2. [必須] フロントエンド設定の更新:
       frontend/src/aws-config.js に上記 frontend_config の値を設定してください。

    3. [必須] フロントエンドのビルド&デプロイ:
       cd ../frontend
       npm install
       npm run build
       aws s3 sync dist/ s3://${aws_s3_bucket.frontend.bucket}/ --delete --profile AWSStudy
       aws cloudfront create-invalidation --distribution-id ${aws_cloudfront_distribution.main.id} --paths "/*" --profile AWSStudy

    4. [任意] 社内マニュアルのアップロード:
       aws s3 cp your-manual.pdf s3://${aws_s3_bucket.documents.bucket}/manuals/ --profile AWSStudy

    5. [任意] PPTXのアップロード (人材プロファイル自動生成):
       aws s3 cp CV.pptx s3://${aws_s3_bucket.documents.bucket}/pptx-source/ --profile AWSStudy

    6. アプリケーションへのアクセス:
       https://${var.domain_name}

    ==========================================
  EOT
}

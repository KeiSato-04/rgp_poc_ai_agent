# =====================================================
# CloudFront Function: Basic認証 + SPA ルーティング
# Basic認証で保護し、SPAルーティング（index.htmlフォールバック）を実行
# =====================================================
resource "aws_cloudfront_function" "spa_routing" {
  name    = "${local.name_prefix}-spa-routing"
  runtime = "cloudfront-js-2.0"
  publish = true
  code    = <<-EOT
    async function handler(event) {
      const request = event.request;

      // Basic認証チェック
      // dc-aiagent:Regrit$2026 のBase64エンコード値
      const expected = 'Basic ZGMtYWlhZ2VudDpSZWdyaXQkMjAyNg==';
      const authHeader = request.headers['authorization'];

      if (!authHeader || authHeader.value !== expected) {
        return {
          statusCode: 401,
          statusDescription: 'Unauthorized',
          headers: {
            'www-authenticate': { value: 'Basic realm="Restricted"' },
            'content-type': { value: 'text/plain; charset=utf-8' }
          },
          body: 'Authentication required.'
        };
      }

      // SPAルーティング: /api/* と拡張子付きパスは素通り、それ以外は index.html
      const uri = request.uri;
      if (!uri.startsWith('/api/') && !uri.includes('.')) {
        request.uri = '/index.html';
      }

      return request;
    }
  EOT
}

# =====================================================
# CloudFront: OAC (Origin Access Control)
# =====================================================
resource "aws_cloudfront_origin_access_control" "frontend" {
  name                              = "${local.name_prefix}-oac"
  description                       = "OAC for frontend S3 bucket"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

# =====================================================
# CloudFront: ディストリビューション
# =====================================================
resource "aws_cloudfront_distribution" "main" {
  enabled             = true
  is_ipv6_enabled     = true
  comment             = "${local.name_prefix} distribution"
  default_root_object = "index.html"
  aliases             = [var.domain_name]
  price_class         = "PriceClass_200"
  web_acl_id          = aws_wafv2_web_acl.cloudfront.arn

  # S3 オリジン (フロントエンド)
  origin {
    domain_name              = aws_s3_bucket.frontend.bucket_regional_domain_name
    origin_id                = "S3-Frontend"
    origin_access_control_id = aws_cloudfront_origin_access_control.frontend.id
  }

  # API Gateway オリジン (バックエンド API)
  origin {
    domain_name = replace(aws_apigatewayv2_api.main.api_endpoint, "https://", "")
    origin_id   = "APIGateway"

    origin_path = "/prod"

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "https-only"
      origin_ssl_protocols   = ["TLSv1.2"]
    }

    custom_header {
      name  = "x-api-key"
      value = aws_apigatewayv2_api.main.id
    }
  }

  # デフォルトキャッシュ動作 (フロントエンド)
  default_cache_behavior {
    allowed_methods        = ["DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT"]
    cached_methods         = ["GET", "HEAD"]
    target_origin_id       = "S3-Frontend"
    viewer_protocol_policy = "redirect-to-https"
    compress               = true

    forwarded_values {
      query_string = false
      cookies {
        forward = "none"
      }
    }

    min_ttl     = 0
    default_ttl = 3600
    max_ttl     = 86400

    function_association {
      event_type   = "viewer-request"
      function_arn = aws_cloudfront_function.spa_routing.arn
    }
  }

  # API パスのキャッシュ動作 (バックエンド API)
  ordered_cache_behavior {
    path_pattern           = "/api/*"
    allowed_methods        = ["DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT"]
    cached_methods         = ["GET", "HEAD", "OPTIONS"]
    target_origin_id       = "APIGateway"
    viewer_protocol_policy = "redirect-to-https"
    compress               = true

    forwarded_values {
      query_string = true
      headers      = ["Authorization", "Content-Type", "Origin"]
      cookies {
        forward = "all"
      }
    }

    min_ttl     = 0
    default_ttl = 0
    max_ttl     = 0
  }

  # SPA フォールバックは viewer-request の CloudFront Function (spa_routing) が
  # /api/* 以外を /index.html に書き換えて担当する。
  # custom_error_response を全体適用すると Lambda Function URL の 4xx も
  # /index.html (text/html) に変換されてしまうため、ここでは設定しない。

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    acm_certificate_arn      = aws_acm_certificate_validation.cloudfront.certificate_arn
    ssl_support_method       = "sni-only"
    minimum_protocol_version = "TLSv1.2_2021"
  }

  depends_on = [aws_acm_certificate_validation.cloudfront]
}

# CloudFront アクセスログ用バケット
resource "aws_s3_bucket" "cloudfront_logs" {
  bucket = "${local.name_prefix}-cf-logs-${random_id.bucket_suffix.hex}"
}

resource "aws_s3_bucket_public_access_block" "cloudfront_logs" {
  bucket                  = aws_s3_bucket.cloudfront_logs.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

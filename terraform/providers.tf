terraform {
  required_version = ">= 1.5.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.70"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.0"
    }
    null = {
      source  = "hashicorp/null"
      version = "~> 3.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.0"
    }
  }
}

# デフォルトプロバイダー (ap-northeast-1 / Tokyo)
provider "aws" {
  region  = var.aws_region
  profile = "AWSStudy"

  default_tags {
    tags = local.common_tags
  }
}

# us-east-1 プロバイダー (CloudFront 用 ACM / WAF)
provider "aws" {
  alias   = "us_east_1"
  region  = "us-east-1"
  profile = "AWSStudy"

  default_tags {
    tags = local.common_tags
  }
}

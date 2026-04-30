# =====================================================
# VPC
# =====================================================
resource "aws_vpc" "main" {
  cidr_block           = "10.0.0.0/16"
  enable_dns_hostnames = true
  enable_dns_support   = true

  tags = { Name = "${local.name_prefix}-vpc" }
}

# =====================================================
# Internet Gateway
# =====================================================
resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id

  tags = { Name = "${local.name_prefix}-igw" }
}

# =====================================================
# Subnets
# =====================================================

# Public subnet — NAT Gateway 配置用
resource "aws_subnet" "public" {
  vpc_id                  = aws_vpc.main.id
  cidr_block              = "10.0.0.0/24"
  availability_zone       = "${var.aws_region}a"
  map_public_ip_on_launch = false

  tags = { Name = "${local.name_prefix}-public" }
}

# Private (internal) subnet — インターネット不可 / VPC エンドポイント経由のみ
# chat_handler / document_manager / kb_sync / pptx_processor
resource "aws_subnet" "private_internal" {
  vpc_id            = aws_vpc.main.id
  cidr_block        = "10.0.1.0/24"
  availability_zone = "${var.aws_region}a"

  tags = { Name = "${local.name_prefix}-private-internal" }
}

# Private (nat) subnet — NAT 経由でインターネット可
# web_search Lambda のみ
resource "aws_subnet" "private_nat" {
  vpc_id            = aws_vpc.main.id
  cidr_block        = "10.0.2.0/24"
  availability_zone = "${var.aws_region}a"

  tags = { Name = "${local.name_prefix}-private-nat" }
}

# =====================================================
# NAT Gateway
# =====================================================
resource "aws_eip" "nat" {
  domain = "vpc"

  tags = { Name = "${local.name_prefix}-nat-eip" }
}

resource "aws_nat_gateway" "main" {
  allocation_id = aws_eip.nat.id
  subnet_id     = aws_subnet.public.id

  tags = { Name = "${local.name_prefix}-nat-gw" }

  depends_on = [aws_internet_gateway.main]
}

# =====================================================
# Route Tables
# =====================================================

# Public (IGW)
resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }

  tags = { Name = "${local.name_prefix}-rt-public" }
}

resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}

# Private internal (デフォルトルートなし = インターネット到達不可)
resource "aws_route_table" "private_internal" {
  vpc_id = aws_vpc.main.id

  tags = { Name = "${local.name_prefix}-rt-private-internal" }
}

resource "aws_route_table_association" "private_internal" {
  subnet_id      = aws_subnet.private_internal.id
  route_table_id = aws_route_table.private_internal.id
}

# Private nat (0.0.0.0/0 → NAT Gateway)
resource "aws_route_table" "private_nat" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block     = "0.0.0.0/0"
    nat_gateway_id = aws_nat_gateway.main.id
  }

  tags = { Name = "${local.name_prefix}-rt-private-nat" }
}

resource "aws_route_table_association" "private_nat" {
  subnet_id      = aws_subnet.private_nat.id
  route_table_id = aws_route_table.private_nat.id
}

# =====================================================
# Managed Prefix Lists (S3 / DynamoDB)
# =====================================================
data "aws_ec2_managed_prefix_list" "s3" {
  name = "com.amazonaws.${var.aws_region}.s3"
}

data "aws_ec2_managed_prefix_list" "dynamodb" {
  name = "com.amazonaws.${var.aws_region}.dynamodb"
}

# =====================================================
# Security Groups
# =====================================================

# VPC Interface Endpoint 用 SG
resource "aws_security_group" "vpc_endpoint" {
  name        = "${local.name_prefix}-vpc-endpoint-sg"
  description = "Allow HTTPS from Lambda functions within VPC"
  vpc_id      = aws_vpc.main.id

  ingress {
    description = "HTTPS from VPC"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = [aws_vpc.main.cidr_block]
  }

  tags = { Name = "${local.name_prefix}-vpc-endpoint-sg" }
}

# Internal Lambda SG (インターネット不可・VPC エンドポイント + S3/DynamoDB のみ)
resource "aws_security_group" "lambda_internal" {
  name        = "${local.name_prefix}-lambda-internal-sg"
  description = "Internal Lambdas: VPC endpoints only, no internet"
  vpc_id      = aws_vpc.main.id

  # Bedrock / Logs interface endpoints (ENI は VPC CIDR 内)
  egress {
    description = "HTTPS to VPC interface endpoints (Bedrock, Logs)"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = [aws_vpc.main.cidr_block]
  }

  # S3 gateway endpoint
  egress {
    description     = "HTTPS to S3 via gateway endpoint"
    from_port       = 443
    to_port         = 443
    protocol        = "tcp"
    prefix_list_ids = [data.aws_ec2_managed_prefix_list.s3.id]
  }

  # DynamoDB gateway endpoint
  egress {
    description     = "HTTPS to DynamoDB via gateway endpoint"
    from_port       = 443
    to_port         = 443
    protocol        = "tcp"
    prefix_list_ids = [data.aws_ec2_managed_prefix_list.dynamodb.id]
  }

  tags = { Name = "${local.name_prefix}-lambda-internal-sg" }
}

# Web Search Lambda SG (NAT 経由でインターネット可)
resource "aws_security_group" "lambda_websearch" {
  name        = "${local.name_prefix}-lambda-websearch-sg"
  description = "Web Search Lambda: internet access via NAT (Tavily API)"
  vpc_id      = aws_vpc.main.id

  egress {
    description = "HTTPS to internet (Tavily API) and AWS services"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "HTTP 8080 to SearXNG (in-VPC)"
    from_port   = 8080
    to_port     = 8080
    protocol    = "tcp"
    cidr_blocks = [aws_vpc.main.cidr_block]
  }

  tags = { Name = "${local.name_prefix}-lambda-websearch-sg" }
}

# =====================================================
# VPC Endpoints: Gateway (無料)
# =====================================================

resource "aws_vpc_endpoint" "s3" {
  vpc_id            = aws_vpc.main.id
  service_name      = "com.amazonaws.${var.aws_region}.s3"
  vpc_endpoint_type = "Gateway"

  route_table_ids = [
    aws_route_table.private_internal.id,
    aws_route_table.private_nat.id,
  ]

  tags = { Name = "${local.name_prefix}-endpoint-s3" }
}

resource "aws_vpc_endpoint" "dynamodb" {
  vpc_id            = aws_vpc.main.id
  service_name      = "com.amazonaws.${var.aws_region}.dynamodb"
  vpc_endpoint_type = "Gateway"

  route_table_ids = [aws_route_table.private_internal.id]

  tags = { Name = "${local.name_prefix}-endpoint-dynamodb" }
}

# =====================================================
# VPC Endpoints: Interface (~$7.30/月/エンドポイント)
# =====================================================

# Bedrock Agent Runtime — chat_handler が InvokeAgent に使用
resource "aws_vpc_endpoint" "bedrock_agent_runtime" {
  vpc_id              = aws_vpc.main.id
  service_name        = "com.amazonaws.${var.aws_region}.bedrock-agent-runtime"
  vpc_endpoint_type   = "Interface"
  subnet_ids          = [aws_subnet.private_internal.id]
  security_group_ids  = [aws_security_group.vpc_endpoint.id]
  private_dns_enabled = true

  tags = { Name = "${local.name_prefix}-endpoint-bedrock-agent-runtime" }
}

# Bedrock Agent — document_manager / kb_sync / pptx_processor が StartIngestionJob に使用
resource "aws_vpc_endpoint" "bedrock_agent" {
  vpc_id              = aws_vpc.main.id
  service_name        = "com.amazonaws.${var.aws_region}.bedrock-agent"
  vpc_endpoint_type   = "Interface"
  subnet_ids          = [aws_subnet.private_internal.id]
  security_group_ids  = [aws_security_group.vpc_endpoint.id]
  private_dns_enabled = true

  tags = { Name = "${local.name_prefix}-endpoint-bedrock-agent" }
}

# Bedrock Runtime — chat_handler がフォローアップ質問生成 (InvokeModel) に使用
resource "aws_vpc_endpoint" "bedrock_runtime" {
  vpc_id              = aws_vpc.main.id
  service_name        = "com.amazonaws.${var.aws_region}.bedrock-runtime"
  vpc_endpoint_type   = "Interface"
  subnet_ids          = [aws_subnet.private_internal.id]
  security_group_ids  = [aws_security_group.vpc_endpoint.id]
  private_dns_enabled = true

  tags = { Name = "${local.name_prefix}-endpoint-bedrock-runtime" }
}

# CloudWatch Logs — Lambda 標準ログ出力用
resource "aws_vpc_endpoint" "logs" {
  vpc_id              = aws_vpc.main.id
  service_name        = "com.amazonaws.${var.aws_region}.logs"
  vpc_endpoint_type   = "Interface"
  subnet_ids          = [aws_subnet.private_internal.id]
  security_group_ids  = [aws_security_group.vpc_endpoint.id]
  private_dns_enabled = true

  tags = { Name = "${local.name_prefix}-endpoint-logs" }
}

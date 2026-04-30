###############################################################################
# SearXNG Self-hosted Meta Search (Fargate + Cloud Map)
#
# 公閁ESearXNG / DDG / Bing ぁEAWS の egress IP に対して anti-bot を返すため、E
# 自前で SearXNG コンチE��めEECS Fargate に常駐させ、Lambda (web_search) から
# http://searxng.<namespace>:8080/search?... で呼び出す構�E、E
#
# 構�E:
#   - ECS Cluster (Fargate)
#   - Task Definition: init コンチE��で settings.yml を生戁EↁEsearxng コンチE��起勁E
#   - Service: 1 タスク常駁E(private_nat サブネチE��で NAT 経由 outbound)
#   - Cloud Map: 冁E�� DNS searxng.<project>.local を発衁E
#   - SG: Lambda websearch SG からのみ 8080 受信
###############################################################################

# ----------------------------------------------------------------------------
# Cloud Map private DNS namespace
# ----------------------------------------------------------------------------
resource "aws_service_discovery_private_dns_namespace" "internal" {
  name        = "${local.name_prefix}.local"
  description = "Internal DNS namespace for ${local.name_prefix}"
  vpc         = aws_vpc.main.id
}

resource "aws_service_discovery_service" "searxng" {
  name = "searxng"

  dns_config {
    namespace_id   = aws_service_discovery_private_dns_namespace.internal.id
    routing_policy = "MULTIVALUE"

    dns_records {
      ttl  = 10
      type = "A"
    }
  }

  health_check_custom_config {
    failure_threshold = 1
  }
}

# ----------------------------------------------------------------------------
# Security Group: SearXNG タスク
#   - Lambda websearch SG からのみ 8080/tcp 受信
#   - egress は 80/443 を�E許可 (上流検索エンジン向け)
# ----------------------------------------------------------------------------
resource "aws_security_group" "searxng_task" {
  name        = "${local.name_prefix}-searxng-sg"
  description = "SearXNG Fargate task: ingress 8080 from Lambda websearch, egress to internet"
  vpc_id      = aws_vpc.main.id

  ingress {
    description     = "HTTP 8080 from Lambda websearch"
    from_port       = 8080
    to_port         = 8080
    protocol        = "tcp"
    security_groups = [aws_security_group.lambda_websearch.id]
  }

  egress {
    description = "HTTPS to upstream search engines"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "HTTP to upstream search engines"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "DNS UDP"
    from_port   = 53
    to_port     = 53
    protocol    = "udp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "DNS TCP"
    from_port   = 53
    to_port     = 53
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = { Name = "${local.name_prefix}-searxng-sg" }
}

# Lambda websearch SG の egress 8080 は vpc.tf の inline egress (VPC CIDR 宛) で定義済み

# ----------------------------------------------------------------------------
# CloudWatch Logs
# ----------------------------------------------------------------------------
resource "aws_cloudwatch_log_group" "searxng" {
  name              = "/aws/ecs/${local.name_prefix}-searxng"
  retention_in_days = 7
}

# ----------------------------------------------------------------------------
# IAM: ECS Task Execution Role
# ----------------------------------------------------------------------------
resource "aws_iam_role" "searxng_task_exec" {
  name = "${local.name_prefix}-searxng-task-exec"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "searxng_task_exec_managed" {
  role       = aws_iam_role.searxng_task_exec.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

# ----------------------------------------------------------------------------
# ECS Cluster
# ----------------------------------------------------------------------------
resource "aws_ecs_cluster" "searxng" {
  name = "${local.name_prefix}-searxng"
}

# ----------------------------------------------------------------------------
# Task Definition
#   - init コンチE�� (alpine): /shared に settings.yml を書ぁE
#   - searxng コンチE��: /etc/searxng を�E有�EリュームでマウンチE
# ----------------------------------------------------------------------------
locals {
  searxng_settings_yml = <<-YAML
    use_default_settings: true
    server:
      secret_key: "${random_password.searxng_secret.result}"
      bind_address: "0.0.0.0"
      port: 8080
      limiter: false
      image_proxy: false
    search:
      safe_search: 0
      autocomplete: ""
      default_lang: "ja"
      formats:
        - html
        - json
    outgoing:
      request_timeout: 8.0
      max_request_timeout: 12.0
      pool_connections: 100
      pool_maxsize: 20
    ui:
      static_use_hash: true
  YAML
}

resource "random_password" "searxng_secret" {
  length  = 64
  special = false
}

resource "aws_ecs_task_definition" "searxng" {
  family                   = "${local.name_prefix}-searxng"
  cpu                      = "256"
  memory                   = "512"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  execution_role_arn       = aws_iam_role.searxng_task_exec.arn

  volume {
    name = "searxng-config"
  }

  container_definitions = jsonencode([
    {
      name      = "init"
      image     = "public.ecr.aws/docker/library/alpine:3.20"
      essential = false
      command = [
        "sh",
        "-c",
        "mkdir -p /shared && cat > /shared/settings.yml <<'__EOF__'\n${local.searxng_settings_yml}\n__EOF__\necho 'settings.yml written:' && head -5 /shared/settings.yml"
      ]
      mountPoints = [{
        sourceVolume  = "searxng-config"
        containerPath = "/shared"
        readOnly      = false
      }]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.searxng.name
          "awslogs-region"        = var.aws_region
          "awslogs-stream-prefix" = "init"
        }
      }
    },
    {
      name      = "searxng"
      image     = "searxng/searxng:latest"
      essential = true
      portMappings = [{
        containerPort = 8080
        protocol      = "tcp"
      }]
      environment = [
        { name = "SEARXNG_BASE_URL", value = "http://searxng.${local.name_prefix}.local:8080/" },
        { name = "INSTANCE_NAME",   value = "${local.name_prefix}-searxng" },
        { name = "UWSGI_WORKERS",   value = "2" },
        { name = "UWSGI_THREADS",   value = "4" },
      ]
      mountPoints = [{
        sourceVolume  = "searxng-config"
        containerPath = "/etc/searxng"
        readOnly      = false
      }]
      dependsOn = [{
        containerName = "init"
        condition     = "COMPLETE"
      }]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = aws_cloudwatch_log_group.searxng.name
          "awslogs-region"        = var.aws_region
          "awslogs-stream-prefix" = "searxng"
        }
      }
    }
  ])
}

# ----------------------------------------------------------------------------
# ECS Service
# ----------------------------------------------------------------------------
resource "aws_ecs_service" "searxng" {
  name            = "${local.name_prefix}-searxng"
  cluster         = aws_ecs_cluster.searxng.id
  task_definition = aws_ecs_task_definition.searxng.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = [aws_subnet.private_nat.id]
    security_groups  = [aws_security_group.searxng_task.id]
    assign_public_ip = false
  }

  service_registries {
    registry_arn = aws_service_discovery_service.searxng.arn
  }

  deployment_minimum_healthy_percent = 0
  deployment_maximum_percent         = 200

  depends_on = [aws_nat_gateway.main]
}

# ----------------------------------------------------------------------------
# Outputs
# ----------------------------------------------------------------------------
output "searxng_internal_url" {
  description = "SearXNG internal URL (called from web_search Lambda)"
  value       = "http://searxng.${local.name_prefix}.local:8080"
}

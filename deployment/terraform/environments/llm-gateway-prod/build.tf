# ==============================================================================
# 컨테이너 이미지 빌드 인프라 — ECR 리포지토리 + CodeBuild
# ==============================================================================
# 로컬 PC 에 Docker 가 없어도 배포할 수 있게, 이미지는 AWS CodeBuild 에서 빌드한다.
#   1) deployment/scripts/build_images.py 가 소스를 zip 으로 묶어 S3(build_source)에 올린다.
#   2) CodeBuild 가 그 zip 을 받아 docker build → ECR push 한다.
#      - amd64 프로젝트: EKS Fargate 서비스 6종(gateway-proxy, admin-api, admin-ui,
#        notification-worker, cost-recorder-worker, migration)
#      - arm64 프로젝트: admin-chat-agent (AgentCore Runtime 은 arm64 전용)
# 빌드 명령은 deployment/codebuild/buildspec.yml 에 있다.
# ==============================================================================

locals {
  # helm values.yaml 의 image.repository 와 같아야 한다(scheduler 는 admin-api 이미지를 재사용).
  service_images = [
    "gateway-proxy",
    "admin-api",
    "admin-ui",
    "notification-worker",
    "cost-recorder-worker",
    "migration",
  ]
  build_name = "${var.project}-${var.environment}-image-build"
}

resource "aws_ecr_repository" "service" {
  for_each = toset(local.service_images)

  name                 = "${var.project}/${each.key}"
  image_tag_mutability = "IMMUTABLE"
  # 이미지는 소스에서 다시 빌드할 수 있으므로 destroy 시 함께 지운다.
  force_delete = true

  image_scanning_configuration {
    scan_on_push = true
  }
  encryption_configuration {
    encryption_type = "AES256"
  }

  tags = var.tags
}

resource "aws_ecr_lifecycle_policy" "service" {
  for_each   = aws_ecr_repository.service
  repository = each.value.name

  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "최근 30개 이미지만 보관"
      selection = {
        tagStatus   = "any"
        countType   = "imageCountMoreThan"
        countNumber = 30
      }
      action = { type = "expire" }
    }]
  })
}

data "aws_caller_identity" "build" {}

resource "aws_s3_bucket" "build_source" {
  bucket        = "${local.build_name}-src-${data.aws_caller_identity.build.account_id}"
  force_destroy = true
  tags          = var.tags
}

resource "aws_s3_bucket_public_access_block" "build_source" {
  bucket                  = aws_s3_bucket.build_source.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "build_source" {
  bucket = aws_s3_bucket.build_source.id
  rule {
    id     = "expire-old-sources"
    status = "Enabled"
    filter {}
    expiration {
      days = 14
    }
  }
}

resource "aws_cloudwatch_log_group" "build" {
  name              = "/aws/codebuild/${local.build_name}"
  retention_in_days = 30
  tags              = var.tags
}

resource "aws_iam_role" "build" {
  name = local.build_name
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "codebuild.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
  tags = var.tags
}

resource "aws_iam_role_policy" "build" {
  name = "build"
  role = aws_iam_role.build.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat([
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.build.arn}:*"
      },
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:GetObjectVersion"]
        Resource = "${aws_s3_bucket.build_source.arn}/*"
      },
      {
        Effect   = "Allow"
        Action   = ["ecr:GetAuthorizationToken"]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:BatchGetImage",
          "ecr:GetDownloadUrlForLayer",
          "ecr:InitiateLayerUpload",
          "ecr:UploadLayerPart",
          "ecr:CompleteLayerUpload",
          "ecr:PutImage",
          "ecr:DescribeImages",
        ]
        Resource = concat(
          [for r in aws_ecr_repository.service : r.arn],
          var.enable_chat_agent ? [module.agentcore_runtime[0].ecr_repository_arn] : [],
        )
      },
      ],
      # admin-chat-agent ECR 은 KMS 로 암호화돼 있어 push 에 키 권한이 필요하다.
      var.enable_chat_agent ? [{
        Effect   = "Allow"
        Action   = ["kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey*", "kms:DescribeKey"]
        Resource = module.agentcore_runtime[0].kms_key_arn
    }] : [])
  })
}

resource "aws_codebuild_project" "build" {
  for_each = {
    amd64 = { type = "LINUX_CONTAINER", image = "aws/codebuild/amazonlinux-x86_64-standard:5.0", compute = "BUILD_GENERAL1_LARGE" }
    arm64 = { type = "ARM_CONTAINER", image = "aws/codebuild/amazonlinux-aarch64-standard:3.0", compute = "BUILD_GENERAL1_LARGE" }
  }

  name          = "${local.build_name}-${each.key}"
  description   = "llm-gateway 컨테이너 이미지 빌드 (${each.key})"
  service_role  = aws_iam_role.build.arn
  build_timeout = 60

  source {
    type      = "S3"
    location  = "${aws_s3_bucket.build_source.bucket}/source.zip"
    buildspec = "deployment/codebuild/buildspec.yml"
  }

  artifacts {
    type = "NO_ARTIFACTS"
  }

  environment {
    type            = each.value.type
    image           = each.value.image
    compute_type    = each.value.compute
    privileged_mode = true # docker build 에 필요

    environment_variable {
      name  = "ECR_REGISTRY"
      value = "${data.aws_caller_identity.build.account_id}.dkr.ecr.${var.aws_region}.amazonaws.com"
    }
    environment_variable {
      name  = "ECR_PREFIX"
      value = var.project
    }
  }

  logs_config {
    cloudwatch_logs {
      group_name = aws_cloudwatch_log_group.build.name
    }
  }

  tags = var.tags
}

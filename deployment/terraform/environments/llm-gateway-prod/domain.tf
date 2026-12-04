# ==============================================================================
# 도메인 + TLS 인증서 (ACM)
# ==============================================================================
# 게이트웨이는 호스트 3개를 쓴다. 모두 var.domain_name 아래에 만든다.
#   gateway   — 사용자 API (Claude Code / Cowork 가 접속)   예: llm.example.com
#   admin_ui  — 관리 콘솔 (웹)                               예: llm-admin.example.com
#   admin_api — Admin API (VK 발급 등, gateway-cli 가 접속)  예: llm-api.example.com
#
# 인증서는 세 이름을 SAN 으로 담은 ACM 인증서 1장이다. ALB 는 이 인증서 하나로 3개
# Ingress 를 모두 서빙한다(같은 ALB group).
#
# DNS 검증 방식:
#   use_route53 = true  — 이 계정의 Route 53 public hosted zone 에 검증 레코드를 만들고
#                         발급 완료까지 기다린다. (권장)
#   use_route53 = false — 검증 레코드를 output `acm_validation_records` 로 보여준다.
#                         외부 DNS(가비아, Cloudflare 등)에 직접 CNAME 을 추가하면 발급된다.
#
# A 레코드(호스트 → ALB)는 여기서 만들지 않는다. ALB 는 helm 설치 후 AWS Load Balancer
# Controller 가 만들기 때문이다. deployment/scripts/upsert-dns.sh 가 그 단계를 맡는다.
# ==============================================================================

locals {
  domain_enabled = var.domain_name != ""

  hostnames = local.domain_enabled ? {
    gateway   = "${var.hostname_prefixes.gateway}.${var.domain_name}"
    admin_ui  = "${var.hostname_prefixes.admin_ui}.${var.domain_name}"
    admin_api = "${var.hostname_prefixes.admin_api}.${var.domain_name}"
  } : null

  # 관리 콘솔 SSO 콜백. tfvars 로 직접 준 값이 있으면 그것을 쓴다.
  admin_ui_callback_urls = (
    length(var.cognito_admin_ui_callback_urls) > 0 ? var.cognito_admin_ui_callback_urls :
    local.domain_enabled ? ["https://${local.hostnames.admin_ui}/api/auth/callback"] : []
  )
  admin_ui_logout_urls = (
    length(var.cognito_admin_ui_logout_urls) > 0 ? var.cognito_admin_ui_logout_urls :
    local.domain_enabled ? ["https://${local.hostnames.admin_ui}/"] : []
  )
}

data "aws_route53_zone" "this" {
  count        = local.domain_enabled && var.use_route53 ? 1 : 0
  zone_id      = var.route53_zone_id != "" ? var.route53_zone_id : null
  name         = var.route53_zone_id == "" ? var.domain_name : null
  private_zone = false
}

resource "aws_acm_certificate" "this" {
  count = local.domain_enabled ? 1 : 0

  domain_name               = local.hostnames.gateway
  subject_alternative_names = [local.hostnames.admin_ui, local.hostnames.admin_api]
  validation_method         = "DNS"

  tags = merge(var.tags, { Name = "${var.project}-${var.environment}" })

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_route53_record" "acm_validation" {
  for_each = local.domain_enabled && var.use_route53 ? {
    for o in aws_acm_certificate.this[0].domain_validation_options : o.domain_name => {
      name   = o.resource_record_name
      type   = o.resource_record_type
      record = o.resource_record_value
    }
  } : {}

  zone_id         = data.aws_route53_zone.this[0].zone_id
  name            = each.value.name
  type            = each.value.type
  records         = [each.value.record]
  ttl             = 300
  allow_overwrite = true
}

resource "aws_acm_certificate_validation" "this" {
  count = local.domain_enabled && var.use_route53 ? 1 : 0

  certificate_arn         = aws_acm_certificate.this[0].arn
  validation_record_fqdns = [for r in aws_route53_record.acm_validation : r.fqdn]
}

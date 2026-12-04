# ==============================================================================
# Helm(ExternalSecret)이 읽는 애플리케이션 시크릿
# ==============================================================================
# 차트는 Secrets Manager 의 아래 경로를 읽는다(charts/llm-gateway/templates/common/secret.yaml).
#   /<project>/<env>/app    virtual_key_encryption_key, nextauth_secret, jwt_jwks_cache_key
#   /<project>/<env>/db     password                    ← aurora 모듈이 만든다
#   /<project>/<env>/redis  password                    ← 여기서 만든다(아래)
# 예전에는 app/redis 를 손으로 create-secret 해야 했다. 값은 terraform 이 생성하므로
# tfstate 에 들어간다 — state 버킷은 암호화·비공개다(bootstrap-tfstate.sh).
#
# ⚠️ virtual_key_encryption_key 를 바꾸면 이미 발급된 VK 를 복호화할 수 없다.
#    ignore_changes 로 terraform 이 다시 생성하지 않게 막아 둔다.
# ==============================================================================

resource "random_id" "app_secret" {
  for_each    = toset(["virtual_key_encryption_key", "nextauth_secret", "jwt_jwks_cache_key"])
  byte_length = 32 # hex 64자 = openssl rand -hex 32
}

resource "aws_secretsmanager_secret" "app" {
  name                    = "/${var.project}/${var.environment}/app"
  description             = "llm-gateway application secrets (Helm ExternalSecret)"
  recovery_window_in_days = 0
  tags                    = var.tags
}

resource "aws_secretsmanager_secret_version" "app" {
  secret_id = aws_secretsmanager_secret.app.id
  secret_string = jsonencode({
    for k, v in random_id.app_secret : k => v.hex
  })

  lifecycle {
    ignore_changes = [secret_string]
  }
}

# ElastiCache AUTH 토큰은 elasticache 모듈이 /<project>/<env>/redis/auth_token 에 평문으로
# 저장한다. 차트는 /<project>/<env>/redis 의 password 속성을 읽으므로 같은 값을 JSON 으로 옮긴다.
data "aws_secretsmanager_secret_version" "redis_auth" {
  secret_id = module.elasticache.auth_token_secret_arn
}

resource "aws_secretsmanager_secret" "redis" {
  name                    = "/${var.project}/${var.environment}/redis"
  description             = "ElastiCache AUTH token for Helm ExternalSecret"
  recovery_window_in_days = 0
  tags                    = var.tags
}

resource "aws_secretsmanager_secret_version" "redis" {
  secret_id     = aws_secretsmanager_secret.redis.id
  secret_string = jsonencode({ password = data.aws_secretsmanager_secret_version.redis_auth.secret_string })
}

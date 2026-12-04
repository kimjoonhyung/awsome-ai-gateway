"""single-account 배포: in-region Claude 5 + Sonnet 5.5 폴백, client 라우팅 정리

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-02

이 리포(new-version)의 기본 배포 형태를 DB 에 반영한다.

1) 모델 — 기본은 **in-region**(접두사 없는 foundation-model ID)
     claude-opus-5    → anthropic.claude-opus-5     (0027 은 global. 프로파일이었다)
     claude-sonnet-5  → anthropic.claude-sonnet-5
   2026-12 기준 ap-northeast-2 에서 두 모델 모두 inferenceTypesSupported 에 ON_DEMAND 가
   있어 foundation-model ID 로 직접 호출된다(0027 작성 당시엔 INFERENCE_PROFILE 뿐이었다).
   full-ID alias(global.anthropic.claude-opus-5 등)는 그대로 global 프로파일을 가리킨다 —
   클라이언트가 global 을 명시하면 global 로 간다.

   그 밖의 alias 는 INACTIVE 로 내린다(행은 지우지 않는다 — usage_logs 등이 FK 로 참조).
   claude-sonnet-5-5(global 프로파일)는 폴백 대상이라 ACTIVE 로 둔다.
   다시 열려면 관리 콘솔 모델 화면에서 상태를 ACTIVE 로 바꾸면 된다.

2) 가용성 폴백 체인 (budget.downgrade_policies, scope=USER)
     claude-opus-5   → claude-sonnet-5-5
     claude-sonnet-5 → claude-sonnet-5-5
   gateway-proxy 는 시작할 때 활성 행을 전부 읽어 from→to 체인을 만든다(scope 무관).
   DowngradeMiddleware(예산 다운그레이드)는 TEAM 행만 보므로 USER 행은 예산과 무관하다.
   scope_id 는 시스템 사용자다(FK 없음 — 어떤 사용자에게도 매칭되지 않는 자리표시).
   체인을 바꾼 뒤에는 gateway-proxy 를 재시작해야 반영된다.

3) client 라우팅 (model.routing_profiles) — 모든 client 를 게이트웨이 계정 안에서 처리
     claude-code : Bedrock native, in-account (0022 의 cross-account role 제거)
     cowork      : Bedrock native, in-account (0009 의 Mantle/도쿄/cross-account 제거)
                   → claude-code 와 같은 모델·폴백 체인을 쓴다
     codex       : enabled=false (OpenAI Responses → Claude 변환이 없어 Claude 전용
                   배포에서는 쓸 수 없다)
   적용 후 Redis 의 routing_profile:* 키(TTL 300s)가 남아 있으면 그 시간 동안은 이전 값이다.
"""
from alembic import op

revision = "0046"
down_revision = "0045"
branch_labels = None
depends_on = None

SYSTEM_USER = "00000000-0000-4000-a000-000000000010"

IN_REGION = {
    "claude-opus-5": "anthropic.claude-opus-5",
    "claude-sonnet-5": "anthropic.claude-sonnet-5",
}
KEEP_ACTIVE = (
    "claude-opus-5",
    "claude-sonnet-5",
    "claude-sonnet-5-5",
    "global.anthropic.claude-opus-5",
    "global.anthropic.claude-sonnet-5",
    "global.anthropic.claude-sonnet-5-5",
)
FALLBACK_CHAIN = (
    ("claude-opus-5", "claude-sonnet-5-5"),
    ("claude-sonnet-5", "claude-sonnet-5-5"),
)


def _in_list(values) -> str:
    return ", ".join(f"'{v}'" for v in values)


def upgrade() -> None:
    # 1) in-region provider_model_id
    for alias, pmid in IN_REGION.items():
        op.execute(
            f"""
            UPDATE model.model_aliases
               SET provider_model_id = '{pmid}',
                   description = '{alias} (in-region {pmid})'
             WHERE alias = '{alias}'
            """
        )

    # 1-b) 이 배포에서 쓰지 않는 alias 는 INACTIVE
    op.execute(
        f"""
        UPDATE model.model_aliases
           SET status = 'INACTIVE'
         WHERE alias NOT IN ({_in_list(KEEP_ACTIVE)})
           AND status <> 'INACTIVE'
        """
    )
    op.execute(
        f"""
        UPDATE model.model_aliases
           SET status = 'ACTIVE'
         WHERE alias IN ({_in_list(KEEP_ACTIVE)})
        """
    )

    # 2) 가용성 폴백 체인
    for src, dst in FALLBACK_CHAIN:
        op.execute(
            f"""
            INSERT INTO budget.downgrade_policies
                (scope, scope_id, threshold_pct, from_model_alias, to_model_alias,
                 is_active, created_by)
            SELECT 'USER', '{SYSTEM_USER}', 100, '{src}', '{dst}', true, '{SYSTEM_USER}'
             WHERE NOT EXISTS (
                SELECT 1 FROM budget.downgrade_policies
                 WHERE scope = 'USER' AND scope_id = '{SYSTEM_USER}'
                   AND from_model_alias = '{src}' AND is_active
             )
            """
        )

    # 3) client 라우팅 — 전부 in-account
    op.execute(
        """
        UPDATE model.routing_profiles
           SET backend = 'invoke', account_role_arn = NULL, external_id = NULL,
               region = 'ap-northeast-2', default_model = NULL, enabled = true,
               updated_at = now()
         WHERE client IN ('claude-code', 'cowork')
        """
    )
    op.execute(
        "UPDATE model.routing_profiles SET enabled = false, updated_at = now() "
        "WHERE client = 'codex'"
    )


def downgrade() -> None:
    """폴백 행을 지우고 0027 의 global 프로파일로 되돌린다.

    INACTIVE 로 내린 alias 와 routing_profiles 는 되돌리지 않는다 — 원래 값이 다른 계정의
    role ARN(0009/0022)이라 이 계정에서는 어차피 동작하지 않는다.
    """
    for src, dst in FALLBACK_CHAIN:
        op.execute(
            f"""
            DELETE FROM budget.downgrade_policies
             WHERE scope = 'USER' AND scope_id = '{SYSTEM_USER}'
               AND from_model_alias = '{src}' AND to_model_alias = '{dst}'
            """
        )
    for alias in IN_REGION:
        op.execute(
            f"""
            UPDATE model.model_aliases
               SET provider_model_id = 'global.anthropic.{alias}'
             WHERE alias = '{alias}'
            """
        )

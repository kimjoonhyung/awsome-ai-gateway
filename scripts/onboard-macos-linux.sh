#!/usr/bin/env bash
# LLM Gateway — Claude Code 연결 (macOS / Linux / WSL)
#
# 사용법 (클라이언트 꾸러미를 푼 폴더에서):
#   bash onboard-macos-linux.sh
#
# 하는 일:
#   1) gateway.env(운영자가 꾸러미에 넣어 준 접속 정보)를 읽는다
#   2) gateway-cli 를 uv 로 설치한다
#   3) 브라우저로 회사 계정(Cognito) 로그인
#   4) Claude Code 가 게이트웨이를 쓰도록 설정한다 (sudo 암호를 물을 수 있음)
# 되돌리기: gateway-cli disable
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
log()  { printf "\033[1;36m[onboard]\033[0m %s\n" "$*"; }
err()  { printf "\033[1;31m[onboard:err]\033[0m %s\n" "$*" >&2; }

# 1) 접속 정보 — 이미 export 된 값이 있으면 그것을 쓴다
if [ -f "$HERE/gateway.env" ]; then
  set -a
  # shellcheck disable=SC1091
  . "$HERE/gateway.env"
  set +a
fi
missing=()
for v in ANTHROPIC_BASE_URL ADMIN_API_URL OIDC_ISSUER_URL OIDC_CLIENT_ID; do
  [ -n "${!v:-}" ] || missing+=("$v")
done
if [ "${#missing[@]}" -gt 0 ]; then
  err "접속 정보가 없습니다: ${missing[*]}"
  err "운영자에게 받은 gateway.env 를 이 스크립트와 같은 폴더에 두세요."
  exit 1
fi

# 2) gateway-cli 설치
if ! command -v uv >/dev/null 2>&1; then
  err "uv 가 필요합니다. 설치: curl -LsSf https://astral.sh/uv/install.sh | sh  (설치 후 새 터미널)"
  exit 1
fi
if ! command -v claude >/dev/null 2>&1; then
  err "Claude Code 가 필요합니다. 설치: curl -fsSL https://claude.ai/install.sh | bash"
  exit 1
fi
CLI_SRC="$HERE/gateway-cli"
[ -d "$CLI_SRC" ] || CLI_SRC="$HERE/../gateway-cli"   # 리포 안에서 실행한 경우
log "gateway-cli 설치 (uv tool, 제거: uv tool uninstall gateway-cli)"
uv tool install --force "$CLI_SRC" >/dev/null
uv tool update-shell >/dev/null 2>&1 || true
export PATH="$HOME/.local/bin:$PATH"

code="$(curl -s -o /dev/null -w '%{http_code}' "${ANTHROPIC_BASE_URL%/}/health" || echo 000)"
if [ "$code" = "200" ]; then log "게이트웨이 연결 확인: 200 OK"; else err "게이트웨이 응답 $code — 네트워크/주소를 확인하세요(계속 진행)"; fi

# 3) 로그인
log "회사 계정 로그인 — 브라우저가 열립니다"
gateway-cli login --issuer-url "$OIDC_ISSUER_URL" --client-id "$OIDC_CLIENT_ID"

# 키를 한 번 발급받는다 — 이때 게이트웨이에 사용자가 등록된다(관리 콘솔 로그인 전 필수).
log "게이트웨이 키 발급 확인"
if GATEWAY_CLI_GATEWAY_URL="$ADMIN_API_URL" api-key-helper >/dev/null; then
  log "키 발급 OK — 게이트웨이에 사용자 등록 완료"
else
  err "키 발급 실패. 위 메시지를 운영자에게 전달하세요"; exit 1
fi

# 4) Claude Code 설정
log "Claude Code 설정 (sudo 암호를 물을 수 있습니다)"
gateway-cli setup \
  --gateway-url "$ANTHROPIC_BASE_URL" --admin-api-url "$ADMIN_API_URL" \
  --issuer-url "$OIDC_ISSUER_URL" --client-id "$OIDC_CLIENT_ID" \
  ${GATEWAY_MODEL:+--model "$GATEWAY_MODEL"} \
  ${GATEWAY_OPUS_MODEL:+--opus-model "$GATEWAY_OPUS_MODEL"} \
  ${GATEWAY_SONNET_MODEL:+--sonnet-model "$GATEWAY_SONNET_MODEL"} \
  ${GATEWAY_HAIKU_MODEL:+--haiku-model "$GATEWAY_HAIKU_MODEL"}

log "완료! 새 터미널에서 'claude' 를 실행하세요. 되돌리기: gateway-cli disable"

#!/usr/bin/env bash
# ==============================================================================
# LLM Gateway — 전체 삭제 (비용 중단)
# ==============================================================================
# 사용법 (리포 루트에서): bash deployment/scripts/teardown.sh prod
#
# 순서가 중요하다. terraform 밖에서 만들어진 것을 먼저 지워야 terraform destroy 가 막히지 않는다.
#   1) Helm 릴리스 삭제 → ALB 가 사라진다 (ALB 가 남아 있으면 VPC 삭제가 실패)
#   2) install-eks.sh 가 만든 Route 53 A 레코드 삭제
#   3) 스크립트로 만든 AgentCore 리소스 삭제 (BI 챗 Runtime·Code Interpreter, 웹서치 Gateway)
#   4) Aurora 삭제 방지 해제 (prod 는 기본으로 켜져 있음)
#   5) Bedrock 호출 로그 S3 버킷 처리 (보관 또는 비우기)
#   6) terraform destroy
# 남는 것: Terraform 상태 버킷/잠금 테이블, Aurora 최종 스냅샷(prod) — 스크립트 끝에 안내한다.
# ==============================================================================
set -euo pipefail
# Windows Git Bash: "/llm-gateway/..." 같은 인자를 Windows 경로로 바꾸지 않게 한다(macOS/Linux 에서는 무시됨).
export MSYS_NO_PATHCONV=1

ENV="${1:-}"
[ "$ENV" = "dev" ] || [ "$ENV" = "prod" ] || { echo "Usage: $0 <dev|prod>"; exit 1; }
: "${AWS_REGION:=${AWS_DEFAULT_REGION:-ap-northeast-2}}"
export AWS_REGION AWS_DEFAULT_REGION="$AWS_REGION"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
REPO_ROOT="$(cd "$DEPLOY_DIR/.." && pwd)"
TF_DIR="$DEPLOY_DIR/terraform/environments/llm-gateway-$ENV"
NAMESPACE="llm-gateway"

R='\033[0;31m'; G='\033[0;32m'; Y='\033[1;33m'; B='\033[0;34m'; N='\033[0m'
info() { echo -e "${B}ℹ${N}  $*"; }
ok()   { echo -e "${G}✓${N}  $*"; }
warn() { echo -e "${Y}⚠${N}  $*"; }
err()  { echo -e "${R}✗${N}  $*" >&2; }

for cmd in aws terraform jq; do
    command -v "$cmd" >/dev/null 2>&1 || { err "필요한 도구 없음: $cmd"; exit 1; }
done
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)

# ── terraform output ──
outputs=$(cd "$TF_DIR" && terraform output -json)
out() { echo "$outputs" | jq -r "$1 // empty"; }
CLUSTER_NAME=$(out '.cluster_name.value')
HOSTS=$(out '.hostnames.value | select(. != null) | [.gateway, .admin_ui, .admin_api] | join(" ")')
ZONE_ID=$(out '.route53_zone_id.value')
CHAT_RUNTIME_NAME=$(out '.chat_agent_runtime_name.value')
INVLOG_BUCKET=$(out '.bedrock_invocation_log_bucket.value')
AURORA_CLUSTER="llm-gateway-${ENV}"

echo "=============================================================="
echo "  LLM Gateway ${ENV} 삭제 — 계정 ${ACCOUNT_ID} / ${AWS_REGION}"
echo "=============================================================="
echo "  EKS 클러스터 : ${CLUSTER_NAME:-없음}"
echo "  도메인       : ${HOSTS:-없음}"
echo ""
warn "DB(사용자·키·사용량 기록)를 포함해 이 환경의 모든 리소스가 삭제됩니다."
read -r -p "  계속하려면 'delete-${ENV}' 를 입력하세요: " answer
[ "$answer" = "delete-${ENV}" ] || { echo "중단했습니다."; exit 1; }

# ── 1) Helm 릴리스 ──
if [ -n "$CLUSTER_NAME" ] && aws eks describe-cluster --name "$CLUSTER_NAME" >/dev/null 2>&1; then
    aws eks update-kubeconfig --name "$CLUSTER_NAME" --alias "$CLUSTER_NAME" >/dev/null
    for rel in "llm-gateway:$NAMESPACE" "prometheus-adapter:observability" "kps:observability"; do
        name="${rel%%:*}"; ns="${rel##*:}"
        if helm status "$name" -n "$ns" >/dev/null 2>&1; then
            info "helm uninstall $name ($ns)"
            helm uninstall "$name" -n "$ns" --wait --timeout 10m || warn "$name 삭제 중 오류 — 계속"
        fi
    done
    kubectl delete namespace "$NAMESPACE" observability --ignore-not-found --wait=true --timeout=5m >/dev/null 2>&1 || true
    ok "Helm 릴리스 / 네임스페이스 삭제"

    info "ALB 삭제 대기"
    for _ in $(seq 1 60); do
        n=$(aws elbv2 describe-load-balancers --query "length(LoadBalancers[?starts_with(LoadBalancerName, 'k8s-llmgatewa')])" --output text)
        [ "$n" = "0" ] && break
        sleep 10
    done
    [ "${n:-0}" = "0" ] && ok "ALB 삭제됨" || warn "ALB 가 아직 남아 있습니다 — EC2 콘솔 > 로드 밸런서에서 확인하세요"
else
    info "EKS 클러스터 없음 — Helm 단계 건너뜀"
fi

# ── 2) Route 53 A 레코드 ──
if [ -n "$ZONE_ID" ] && [ -n "$HOSTS" ]; then
    for h in $HOSTS; do
        rec=$(aws route53 list-resource-record-sets --hosted-zone-id "$ZONE_ID" \
            --query "ResourceRecordSets[?Name=='${h}.' && Type=='A'] | [0]" --output json)
        if [ "$rec" != "null" ]; then
            aws route53 change-resource-record-sets --hosted-zone-id "$ZONE_ID" \
                --change-batch "{\"Changes\":[{\"Action\":\"DELETE\",\"ResourceRecordSet\":${rec}}]}" >/dev/null
            ok "Route 53 A 레코드 삭제: $h"
        fi
    done
fi

# ── 3) AgentCore (스크립트로 만든 것) ──
if [ -n "$CHAT_RUNTIME_NAME" ]; then
    rid=$(aws bedrock-agentcore-control list-agent-runtimes \
        --query "agentRuntimes[?agentRuntimeName=='${CHAT_RUNTIME_NAME}'].agentRuntimeId | [0]" --output text 2>/dev/null || echo None)
    if [ -n "$rid" ] && [ "$rid" != "None" ]; then
        aws bedrock-agentcore-control delete-agent-runtime --agent-runtime-id "$rid" >/dev/null
        ok "BI 챗 Runtime 삭제 요청: $rid"
    fi
    cid=$(aws bedrock-agentcore-control list-code-interpreters \
        --query "codeInterpreterSummaries[?name=='${CHAT_RUNTIME_NAME}_interp'].codeInterpreterId | [0]" --output text 2>/dev/null || echo None)
    if [ -n "$cid" ] && [ "$cid" != "None" ]; then
        aws bedrock-agentcore-control delete-code-interpreter --code-interpreter-id "$cid" >/dev/null
        ok "Code Interpreter 삭제 요청: $cid"
    fi
fi
if command -v uv >/dev/null 2>&1; then
    info "웹서치 Gateway 삭제 (us-east-1)"
    ENV="$ENV" uv run --quiet --no-project --with boto3 python "$DEPLOY_DIR/scripts/provision_agentcore_websearch.py" teardown \
        || warn "웹서치 Gateway 삭제 실패 — AgentCore 콘솔(us-east-1)에서 llm-gateway-${ENV}-websearch 를 확인하세요"
else
    warn "uv 가 없어 웹서치 Gateway 를 지우지 못했습니다: uv run --no-project --with boto3 python deployment/scripts/provision_agentcore_websearch.py teardown"
fi

# ── 4) Aurora 삭제 방지 해제 ──
if aws rds describe-db-clusters --db-cluster-identifier "$AURORA_CLUSTER" >/dev/null 2>&1; then
    aws rds modify-db-cluster --db-cluster-identifier "$AURORA_CLUSTER" \
        --no-deletion-protection --apply-immediately >/dev/null
    ok "Aurora 삭제 방지 해제: $AURORA_CLUSTER"
fi

# ── 5) Bedrock 호출 로그 버킷 ──
if [ -n "$INVLOG_BUCKET" ] && aws s3api head-bucket --bucket "$INVLOG_BUCKET" >/dev/null 2>&1; then
    echo ""
    warn "Bedrock 호출 로그 버킷(${INVLOG_BUCKET})에는 감사용 프롬프트/응답 본문이 들어 있습니다."
    read -r -p "  [k] 버킷은 남기고 나머지만 삭제 / [d] 버킷까지 비우고 삭제 (k/d): " choice
    if [ "$choice" = "d" ]; then
        info "버킷 비우는 중 (모든 버전)"
        while :; do
            batch=$(aws s3api list-object-versions --bucket "$INVLOG_BUCKET" --max-items 500 --output json \
                | jq -c '{Objects: ([.Versions[]?, .DeleteMarkers[]?] | map({Key, VersionId})), Quiet: true}')
            [ "$(echo "$batch" | jq '.Objects | length')" = "0" ] && break
            aws s3api delete-objects --bucket "$INVLOG_BUCKET" --delete "$batch" >/dev/null
        done
        ok "버킷 비움"
    else
        (cd "$TF_DIR" && terraform state list | grep 'module.bedrock_invocation_logging.aws_s3_bucket' \
            | while read -r addr; do terraform state rm "$addr" >/dev/null; done)
        ok "버킷은 terraform 관리에서 빼고 남겨 둡니다: $INVLOG_BUCKET"
    fi
fi

# ── 6) terraform destroy ──
echo ""
info "terraform destroy (20~30분)"
(cd "$TF_DIR" && terraform destroy -auto-approve)
ok "terraform destroy 완료"

# 로컬 산출물 정리
rm -f "$DEPLOY_DIR/.image-tag"

echo ""
ok "삭제 완료. 아래는 남아 있습니다(필요하면 직접 삭제):"
echo "    - Terraform 상태: s3://llm-gateway-vanilla-tfstate-${ACCOUNT_ID} , DynamoDB llm-gateway-vanilla-tflock"
[ "$ENV" = "prod" ] && echo "    - Aurora 최종 스냅샷: aws rds describe-db-cluster-snapshots --snapshot-type manual"
echo "    - Cognito 사용자 풀은 terraform 과 함께 삭제됐습니다(사용자 목록 포함)."

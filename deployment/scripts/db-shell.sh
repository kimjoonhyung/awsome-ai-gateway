#!/usr/bin/env bash
# ==============================================================================
# 게이트웨이 DB(Aurora)에 SQL 을 실행한다.
# ==============================================================================
# DB 는 VPC 안에만 열려 있어 내 PC 에서 바로 접속할 수 없다. 이 스크립트는 클러스터 안에
# 임시 파드(migration 이미지, psql 포함)를 띄워 관리자 계정으로 SQL 을 실행하고 파드를 지운다.
#
# 사용법 (리포 루트에서):
#   bash deployment/scripts/db-shell.sh prod -c "SELECT alias, status FROM model.model_aliases"
#   bash deployment/scripts/db-shell.sh prod -f my.sql
#
# ⚠️ 관리자(master) 권한으로 실행된다. 쓰기 SQL 은 내용을 두 번 확인하고 실행할 것.
# ==============================================================================
set -euo pipefail
export MSYS_NO_PATHCONV=1

ENV="${1:-}"; shift || true
[ "$ENV" = "dev" ] || [ "$ENV" = "prod" ] || { echo "Usage: $0 <dev|prod> -c \"SQL\" | -f file.sql"; exit 1; }
MODE="${1:-}"; ARG="${2:-}"
case "$MODE" in
    -c) SQL="$ARG" ;;
    -f) SQL="$(cat "$ARG")" ;;
    *)  echo "Usage: $0 <dev|prod> -c \"SQL\" | -f file.sql"; exit 1 ;;
esac

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
TF_DIR="$DEPLOY_DIR/terraform/environments/llm-gateway-$ENV"
NAMESPACE="llm-gateway"
: "${AWS_REGION:=${AWS_DEFAULT_REGION:-ap-northeast-2}}"

outputs=$(cd "$TF_DIR" && terraform output -json)
DB_HOST=$(echo "$outputs" | jq -r '.application_db_endpoint.value // .aurora_endpoint.value')
TAG="${IMAGE_TAG:-$(tr -d '[:space:]' < "$DEPLOY_DIR/.image-tag")}"
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
IMAGE="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/llm-gateway/migration:${TAG}"
POD="db-shell-$(date +%s)"

overrides=$(jq -n --arg pod "$POD" --arg image "$IMAGE" --arg host "$DB_HOST" --arg sql "$SQL" \
    '{spec:{containers:[{name:$pod, image:$image,
        command:["sh","-c","psql \"host=$DB_HOST port=5432 dbname=gateway user=postgres_admin sslmode=require\" -v ON_ERROR_STOP=1 -P pager=off -c \"$SQL\""],
        env:[{name:"PGPASSWORD", valueFrom:{secretKeyRef:{name:"llm-gateway-db", key:"master_password"}}},
             {name:"DB_HOST", value:$host}, {name:"SQL", value:$sql}]}]}}')

kubectl run "$POD" -n "$NAMESPACE" --restart=Never --image="$IMAGE" --overrides="$overrides" >/dev/null
echo "(Fargate 파드 시작 대기 — 보통 40~90초)" >&2
phase=""
for _ in $(seq 1 60); do
    phase=$(kubectl get pod "$POD" -n "$NAMESPACE" -o jsonpath='{.status.phase}' 2>/dev/null || echo "")
    case "$phase" in Succeeded|Failed) break ;; esac
    sleep 5
done
kubectl logs "$POD" -n "$NAMESPACE" 2>/dev/null || true
kubectl delete pod "$POD" -n "$NAMESPACE" --ignore-not-found >/dev/null 2>&1
[ "$phase" = "Succeeded" ] || { echo "SQL 실행 실패 (phase=$phase)" >&2; exit 1; }

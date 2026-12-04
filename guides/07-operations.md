# 7. 운영

## 코드나 설정을 바꿨을 때 (업데이트)

| 바꾼 것 | 반영 방법 |
|---|---|
| 서비스 소스 코드 | `py deployment/scripts/build_images.py` → `bash deployment/scripts/install-eks.sh prod` |
| BI 챗 에이전트 코드 | `py deployment/scripts/build_images.py --only admin-chat-agent` → `py deployment/scripts/deploy_chat_agent.py` |
| DB 스키마 (`db/versions/`) | 이미지 빌드 → `install-eks.sh` (Helm 설치 전에 마이그레이션 Job 이 자동 실행) |
| `terraform.tfvars` | `terraform plan -out tf.plan && terraform apply tf.plan` → `install-eks.sh` |
| 서비스 규모·환경변수 (`values-eks-fargate-prod.yaml`) | `install-eks.sh` |

- `build_images.py` 는 실행할 때마다 새 태그(시각)를 만들고 `deployment/.image-tag` 에 적습니다.
  `install-eks.sh` 는 그 태그로 **모든** 서비스를 올리므로, 일부만 다시 빌드(`--only`)했다면 `--tag` 로 같은 태그를 쓰거나 전체를 다시 빌드하세요.
- 되돌리기: `helm history llm-gateway -n llm-gateway` 로 이전 리비전을 보고 `helm rollback llm-gateway <번호> -n llm-gateway`.

## DB 에 SQL 실행하기

DB 는 VPC 안에만 열려 있습니다. 클러스터 안에 임시 파드를 띄워 실행하는 도우미를 쓰세요(40~90초 걸림):

```bash
bash deployment/scripts/db-shell.sh prod -c "SELECT alias, provider_model_id, status FROM model.model_aliases WHERE status='ACTIVE'"
bash deployment/scripts/db-shell.sh prod -f my.sql
```

⚠️ 관리자 권한으로 실행됩니다. 쓰기 SQL 은 두 번 확인하세요.

## 모델 바꾸기

### 관리 콘솔에서 (권장)

**모델 관리** 메뉴에서 모델을 켜고 끄거나(ACTIVE/INACTIVE), 실제 Bedrock 모델 ID 와 단가를 바꿀 수 있습니다.
바뀐 내용은 최대 5분 안에 반영됩니다(캐시).

- in-region 으로 쓰려면 모델 ID 를 접두사 없이(`anthropic.claude-...`), global 로 쓰려면 `global.anthropic.claude-...` 로 적습니다.
- 새 모델 ID 가 IAM 허용 범위(`terraform.tfvars` 의 `bedrock_allowed_model_arns`) 안에 있어야 합니다.
  기본값은 `anthropic.claude-*` 전체라 Claude 모델은 그대로 됩니다.

### 사용자 PC 의 모델 설정 (Claude Code `/model` · Cowork 모델 목록)

게이트웨이에서 모델을 켜고 끄는 것과 별개로, **사용자 PC 의 Claude Code·Cowork 가 어떤 모델을 보여 주고 어떤 이름으로
요청할지**는 한 줄 설치 스크립트가 정합니다. 기본 상태에서 사용자는 이렇게 봅니다.

```
Select model
❯ 1. Default (recommended)  Use the default model (currently Opus 5)
  2. Opus 5                 Custom Opus model (claude-opus-5)
  3. Sonnet 5               Custom Sonnet model (claude-sonnet-5)
```

이 값들은 `deployment/charts/llm-gateway/values-eks-fargate-prod.yaml` 의 `adminApi.env` 에 있습니다.

| 설정 | 기본값 | 사용자 PC 에 들어가는 곳 | 뜻 |
|---|---|---|---|
| `CLIENT_MODEL` | `claude-opus-5` | `ANTHROPIC_MODEL` | Claude Code 기본 모델("Default") |
| `CLIENT_OPUS_MODEL` | `claude-opus-5` | `ANTHROPIC_DEFAULT_OPUS_MODEL` | `/model` 의 Opus 항목이 부르는 게이트웨이 모델 |
| `CLIENT_SONNET_MODEL` | `claude-sonnet-5` | `ANTHROPIC_DEFAULT_SONNET_MODEL` | `/model` 의 Sonnet 항목이 부르는 게이트웨이 모델 |
| `CLIENT_HAIKU_MODEL` | `claude-sonnet-5` | `ANTHROPIC_SMALL_FAST_MODEL` | **배경 작업**(WebFetch 요약, 제목 생성 등) 모델. `/model` 에는 안 보임 |
| `CLIENT_AVAILABLE_MODELS` | `opus,sonnet` | `availableModels` | `/model` 에 보일 항목. 목록에 없는 모델을 고르면 기본 모델로 바뀌어 나감 |
| `CLIENT_COWORK_MODELS` | `claude-opus-5,claude-sonnet-5` | Cowork 정책 `inferenceModels` | Cowork 화면의 모델 목록(첫 항목이 기본) |

사용자 PC 의 `~/.claude/settings.json` 에는 이렇게 들어갑니다(기존 설정은 그대로 두고 이 값들만 추가):

```json
{
  "env": {
    "ANTHROPIC_BASE_URL": "https://llm.example.com",
    "ANTHROPIC_MODEL": "claude-opus-5",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "claude-opus-5",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "claude-sonnet-5",
    "ANTHROPIC_SMALL_FAST_MODEL": "claude-sonnet-5",
    "CLAUDE_CODE_USE_BEDROCK": "0",
    "...": "로그인 설정(OIDC_*) 등"
  },
  "apiKeyHelper": "C:/Users/<사용자>/.local/bin/api-key-helper.exe",
  "availableModels": ["opus", "sonnet"]
}
```

**바꾸는 순서**

1. `values-eks-fargate-prod.yaml` 의 값을 고칩니다. 예: Sonnet 항목을 Sonnet 5.5 로 바꾸기
   ```yaml
   CLIENT_SONNET_MODEL: "claude-sonnet-5-5"
   ```
2. 게이트웨이에 반영합니다: `bash deployment/scripts/install-eks.sh prod` (이미지 빌드는 필요 없습니다)
3. 사용자에게 **설치 명령을 한 번 다시 실행**하도록 안내합니다(`irm https://llm-api.<도메인>/install.ps1 | iex`).
   이미 설치된 PC 의 설정은 자동으로 바뀌지 않습니다. 재실행하면 바뀐 값으로 덮어쓰고, 예전 버전이 썼지만 이제 안 쓰는 값은 지웁니다.

**주의할 점**

- 여기 적는 모델 이름은 **게이트웨이에서 활성(ACTIVE)인 alias** 여야 합니다(관리 콘솔 > 모델 관리). 꺼진 모델을 적으면 사용자가 고르는 순간 `404 ... is inactive` 가 납니다.
- **배경 작업 모델(`CLIENT_HAIKU_MODEL`)을 비우지 마세요.** 비우면 Claude Code 가 자체 기본 Haiku 모델을 부르는데, 게이트웨이에서 Haiku 가 꺼져 있으면 배경 작업이 실패합니다.
- Haiku 를 `/model` 에 다시 보이게 하려면 ① 관리 콘솔에서 Haiku alias 를 켜고 ② `CLIENT_AVAILABLE_MODELS: "opus,sonnet,haiku"` 로 바꿉니다.
  `ANTHROPIC_DEFAULT_HAIKU_MODEL` 은 일부러 쓰지 않습니다 — 이 값을 넣으면 `/model` 에 "Custom Haiku model" 항목이 생기는데,
  그 항목은 실제로 부르는 모델(예: Sonnet) 기준으로 허용 여부가 정해져 `availableModels` 로 숨길 수 없습니다(실측).
- `availableModels` 의 `opus`, `sonnet` 은 **계열(family)** 이름이라 Opus 5·5.5 처럼 같은 계열의 다른 버전도 허용됩니다.
  특정 버전만 허용하려면 모델 ID(`claude-opus-5`)를 적으세요.
- `availableModels` 는 사용자 화면을 정리하는 기능입니다. **실제 접근 통제는 게이트웨이**(모델 ACTIVE/INACTIVE, 팀·사용자별 허용 모델)가 합니다.
  사용자가 설정 파일을 직접 고쳐도 게이트웨이가 허용하지 않은 모델은 호출되지 않습니다.

**확인 방법**

- 사용자 PC: Claude Code 에서 `/model` → 위 목록과 같은지, `/status` → API 주소가 `https://llm.<도메인>` 인지
- 서버: 관리 콘솔 대시보드의 모델별 비중, 또는
  `bash deployment/scripts/db-shell.sh prod -c "SELECT model_alias, client, count(*) FROM usage.usage_logs WHERE requested_at > now() - interval '1 hour' GROUP BY 1,2"`

### 대체 모델(폴백) 체인 바꾸기

체인은 DB 테이블 `budget.downgrade_policies` 의 **USER 범위** 행으로 정합니다(마이그레이션 0046 이 기본값을 넣음).

```bash
# 현재 체인 보기
bash deployment/scripts/db-shell.sh prod -c "SELECT from_model_alias, to_model_alias, is_active FROM budget.downgrade_policies WHERE scope='USER'"

# 예: claude-opus-5 의 대체를 claude-sonnet-5 로 바꾸기
bash deployment/scripts/db-shell.sh prod -c "UPDATE budget.downgrade_policies SET to_model_alias='claude-sonnet-5' WHERE scope='USER' AND from_model_alias='claude-opus-5' AND is_active"

# gateway-proxy 는 시작할 때 체인을 읽으므로 재시작해야 반영됩니다
kubectl rollout restart deployment/llm-gateway-gateway-proxy -n llm-gateway
```

- 대체로 넘어가는 경우: 상류 5xx(502/503/504), 연결 오류·타임아웃, **상류 429(쿼터 초과)**.
  429 폴백은 `values-eks-fargate-prod.yaml` 의 `gatewayProxy.env.FALLBACK_ON_THROTTLE` 로 끌 수 있습니다.
- 넘어가지 않는 경우: 400(잘못된 요청), 403/404(권한·모델 없음), **게이트웨이 자체 제한**(예산·사용량 제한)으로 막힌 429.
- 대체 모델은 원래 모델과 같은 공급자(Bedrock)여야 하고, 최대 5단계까지 이어집니다.
- 대체가 일어나면 응답 헤더에 `x-llm-gateway-fallback-from: <원래 모델>` 이 붙고, 사용 기록에도 남습니다.

### 다른 리전에 배포한다면

마이그레이션 `db/versions/0046_single_account_inregion_models.py` 가 서울(ap-northeast-2) 기준 값을 넣습니다.
배포 **전에** 이 파일의 `IN_REGION`(모델 ID), `KEEP_ACTIVE`, `FALLBACK_CHAIN`, routing_profiles 의 `region` 을 그 리전에 맞게 고치세요.
배포 후라면 위의 관리 콘솔 / SQL 로 바꾸면 됩니다.

## 예산 · 사용량 제한

- **예산 관리**: 팀 / 사용자 / 앱(Claude Code·Cowork 각각) 월 예산. 예산이 없는 **팀**은 차단, 예산이 없는 **사용자**는 팀 예산만 적용됩니다.
- **Rate Limits**: 분당 요청 수(RPM)·토큰 수(TPM)·비용. 사용자 → 팀 → 전체 순서로 검사합니다.
- 응답 헤더 `x-budget-used` / `x-budget-limit` 로 현재 사용액을 볼 수 있습니다.

> 단가: 기본 단가는 Anthropic 공시가(global 기준)로 들어가 있습니다. in-region 호출 단가가 다르다면
> **모델 관리** 에서 단가를 고치세요. 바꾼 단가는 그 이후 요청부터 적용됩니다.

## 웹서치

- 클라이언트별로 켜고 끕니다(기본: Claude Code, Cowork 켜짐).
  ```bash
  bash deployment/scripts/db-shell.sh prod -c "UPDATE model.routing_profiles SET web_search_enabled=false WHERE client='cowork'"
  ```
  5분 안에 반영됩니다.
- 비용: 성공한 검색 1,000회당 약 $7 (AgentCore 관리형 웹서치, us-east-1).
- 웹서치 Gateway 자체를 지우려면: `uv run --no-project --with boto3 python deployment/scripts/provision_agentcore_websearch.py teardown`
  후 `install-eks.sh` 를 다시 실행하세요.

## 호출 로그 (감사)

- Bedrock 호출 로그는 CloudWatch Logs `/aws/bedrock/modelinvocations/llm-gateway-prod` 에, 100KB 가 넘는 본문은
  S3 `llm-gateway-prod-bedrock-invlogs-<계정>-<리전>` 에 쌓입니다(기본 30일 보관).
- 관리 콘솔 **모니터링** 에서 요청별로 대조할 수 있습니다.
- global 프로파일로 호출한 요청도 **요청을 받은 리전**(배포 리전) 로그 그룹에 기록됩니다.

## 규모 조정

`terraform.tfvars` 에서 인프라 크기를, `deployment/charts/llm-gateway/values-eks-fargate-prod.yaml` 에서 서비스 수를 정합니다.

| 항목 | 기본값 | 줄일 때 예시 | 어디서 |
|---|---|---|---|
| Aurora 인스턴스 | `db.r7g.large` × 2 | `db.t4g.medium` | `aurora_prod_instance_class` |
| Valkey 노드 | `cache.r7g.large` | `cache.t4g.medium` | `elasticache_prod_node_type` |
| Valkey 샤드당 replica | 2 (총 9노드) | 1 (총 6노드) | `elasticache_prod_replicas_per_node_group` |
| gateway-proxy 파드 | 최소 3 / 최대 30 | 최소 2 | `gatewayProxy.autoscaling` |
| admin-api 파드 | 최소 3 | 최소 2 | `adminApi.autoscaling` |

> ⚠️ 줄이는 값은 이 리포에서 아직 실측하지 않았습니다. 특히 Aurora 인스턴스 클래스를 바꾸면 인스턴스가 교체되며
> 몇 분간 연결이 끊길 수 있으니, 사용이 적은 시간에 `terraform plan` 을 먼저 확인하고 적용하세요.

## 상태 보기

```bash
kubectl get pods -n llm-gateway                                   # 파드 상태
kubectl logs -n llm-gateway deploy/llm-gateway-gateway-proxy --tail=50
kubectl get hpa -n llm-gateway                                     # 자동 확장 상태
```

Grafana: `kubectl port-forward -n observability svc/kps-grafana 3000:80` 후 http://localhost:3000
(비밀번호: `kubectl -n observability get secret kps-grafana-admin -o jsonpath='{.data.admin-password}' | base64 -d`)

## 시스템 계정

DB 에 `admin@example.com`(System Admin)과 `service-token@system.internal` 사용자가 있습니다.
모델·정책 행의 `created_by` 로 쓰이는 **내부 계정**이라 로그인 경로가 없습니다. 지우지 마세요.

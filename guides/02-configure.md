# 2. 설정 파일 작성

고칠 파일은 **하나**입니다: `deployment/terraform/environments/llm-gateway-prod/terraform.tfvars`

도메인, 관리자 이메일, 선택 기능을 여기에 적으면 Terraform 과 배포 스크립트가 나머지 값
(인증서, DNS, 시크릿, Helm 설정)을 자동으로 만들고 연결합니다.

## 2-1. 예시 파일 복사

```bash
cd deployment/terraform/environments/llm-gateway-prod
cp terraform.tfvars.example terraform.tfvars
```

편집기로 `terraform.tfvars` 를 엽니다. (Windows: `notepad terraform.tfvars`, macOS: `open -e terraform.tfvars`)

## 2-2. 꼭 바꿀 것 4가지

### ① 도메인

```hcl
domain_name = "example.com"
hostname_prefixes = {
  gateway   = "llm"
  admin_ui  = "llm-admin"
  admin_api = "llm-api"
}
use_route53 = true
```

- `domain_name` 아래에 호스트 3개가 생깁니다: `llm.example.com`, `llm-admin.example.com`, `llm-api.example.com`.
  이름이 이미 쓰이고 있다면 `hostname_prefixes` 를 바꾸세요.
- **Route 53 을 쓰는 경우** (`use_route53 = true`): 그 도메인의 **퍼블릭 호스팅 영역이 이 AWS 계정에** 있어야 합니다.
  인증서 검증과 A 레코드가 자동으로 만들어집니다. 기존 레코드는 건드리지 않습니다.
  ```bash
  aws route53 list-hosted-zones-by-name --dns-name example.com --max-items 1 --query 'HostedZones[0].Name'
  ```
- **외부 DNS 를 쓰는 경우** (`use_route53 = false`): 배포 중에 두 번, 레코드를 직접 추가하라는 안내가 나옵니다.
  1. ACM 인증서 검증용 CNAME 3개 (`terraform output acm_validation_records`)
  2. 호스트 → ALB CNAME 3개 (`install-eks.sh` 가 끝에 출력)

> **도메인이 아직 없나요?** 회사 DNS 팀에 하위 도메인 위임을 받거나, 레코드만 추가받거나, Route 53 에서 구입하는 방법이 있습니다
> → [2-A. 도메인이 아직 없을 때](02-domain-options.md). 도메인 없이(`domain_name = ""`) 배포하면 HTTP 시험 모드로만 뜹니다.

### ② EKS 관리자

```bash
aws sts get-caller-identity --query Arn --output text
```

나온 값을 `principal_arn` 에 넣습니다.

> **작업 서버(점프 호스트)에서 배포한다면** 작업 서버 스택 출력의 `RoleArn`
> (`arn:aws:iam::<계정>:role/llm-gateway-jumphost-role`)을 넣습니다. 내 PC 계정도 함께 관리자로 두고 싶으면
> 아래처럼 항목을 두 개 적습니다.
> ```hcl
> eks_access_entries = {
>   deployer = { principal_arn = "arn:aws:iam::123456789012:user/your-name", policy_associations = { admin = {
>     policy_arn = "arn:aws:eks::aws:cluster-access-policy/AmazonEKSClusterAdminPolicy", access_scope = { type = "cluster" } } } }
>   jumphost = { principal_arn = "arn:aws:iam::123456789012:role/llm-gateway-jumphost-role", policy_associations = { admin = {
>     policy_arn = "arn:aws:eks::aws:cluster-access-policy/AmazonEKSClusterAdminPolicy", access_scope = { type = "cluster" } } } }
> }
> ```
> 여기 적은 관리자 전원이 클러스터 시크릿 암호화 KMS 키의 관리자로도 등록됩니다.

```hcl
eks_access_entries = {
  deployer = {
    principal_arn = "arn:aws:iam::123456789012:user/your-name"
    ...
```

- ⚠️ 클러스터를 만든 사람에게도 **자동으로 권한이 생기지 않습니다.** 이 값이 틀리면 `kubectl` 이 전부 거부되고
  서비스 배포(3단계 후반)가 실패합니다.
- SSO/역할로 로그인했다면 Arn 이 `arn:aws:sts::<계정>:assumed-role/<역할>/<세션>` 처럼 나옵니다.
  이때는 `arn:aws:iam::<계정>:role/<역할>` 로 바꿔 적으세요. (SSO 역할은 `role/aws-reserved/sso.amazonaws.com/...` 경로가 붙을 수 있습니다 —
  `aws iam list-roles --query "Roles[?contains(RoleName,'<역할>')].Arn"` 으로 정확한 ARN 을 찾으세요.)

### ③ 첫 관리자 이메일

```hcl
admin_emails = ["you@example.com"]
```

이 이메일로 Cognito 사용자를 만들고 처음 로그인하면 관리자가 됩니다([4단계](04-first-admin.md)).
Cognito 임시 비밀번호가 이 주소로 가므로 **실제로 받을 수 있는 주소**여야 합니다.

### ④ 태그

비용을 나눠 보기 위한 태그입니다. 원하는 값으로 바꾸세요.

## 2-3. 나머지 설정 (기본값으로 충분)

| 항목 | 기본값 | 설명 |
|---|---|---|
| `aws_region` | `ap-northeast-2` | 다른 리전이면 모델 가용성을 먼저 확인([1단계](01-prerequisites-windows.md#bedrock-모델-확인)) |
| `cognito_groups` | `Claude_Default`, `ClaudeAdmin` | 팀 = `Claude_<팀이름>` 그룹. 나중에 Cognito 콘솔에서 추가해도 됩니다 |
| `bedrock_allowed_model_arns` | Anthropic Claude 전체 | 게이트웨이 IAM 이 호출할 수 있는 모델 범위 |
| `enable_chat_agent`, `enable_chat_db_tools` | `true` | BI 챗 에이전트 |
| `enable_bedrock_invocation_logging` | `true` | 아래 주의 참고 |
| 규모 관련 3개 | 주석 | 비용을 줄이려면 [7. 운영 — 규모 조정](07-operations.md#규모-조정) |

> ⚠️ **호출 로깅은 계정 단위입니다.** Bedrock 호출 로깅을 켜면 그 리전에서 일어나는 **계정 전체**의 Bedrock 호출
> (게이트웨이가 아닌 다른 앱 포함) 요청/응답이 기록됩니다. 게이트웨이 전용 계정이 아니라면 이 점을 확인하고 켜세요.
> 또, 리전당 설정이 하나뿐이라 이미 다른 도구가 켜 두었다면 덮어씁니다. 먼저 확인:
> ```bash
> aws bedrock get-model-invocation-logging-configuration
> ```
> 아무것도 안 나오면 비어 있는 것입니다.

## 2-4. 어떤 모델을 쓰게 되나

모델 구성은 Terraform 이 아니라 DB 마이그레이션(`db/versions/0046_*`)이 정하고, 배포 후 관리 콘솔에서 바꿀 수 있습니다.

| 이름(alias) | 실제 Bedrock 모델 | 비고 |
|---|---|---|
| `claude-opus-5` | `anthropic.claude-opus-5` | 서울 in-region. 기본 |
| `claude-sonnet-5` | `anthropic.claude-sonnet-5` | 서울 in-region |
| `claude-sonnet-5-5` | `global.anthropic.claude-sonnet-5-5` | global. 위 두 모델의 **대체 모델** |

- 위 두 모델이 장애(5xx)·타임아웃·**쿼터 초과(429)** 로 실패하면 게이트웨이가 자동으로 `claude-sonnet-5-5` 로 다시 보냅니다.
- 나머지 모델(Haiku, Fable, GPT 등)은 비활성 상태로 등록돼 있어 호출하면 거부됩니다. 관리 콘솔에서 켤 수 있습니다.
- 다른 리전에 배포한다면 이 표를 그 리전에 맞게 바꿔야 합니다 → [7. 운영 — 모델 바꾸기](07-operations.md#모델-바꾸기)

다음: [3. 배포](03-deploy.md)

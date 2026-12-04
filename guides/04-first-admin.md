# 4. 첫 관리자 로그인 · 팀 예산 설정

배포 직후에는 사용자가 없습니다. 이 단계에서 관리자 1명을 만들고, 사용자가 실제로 모델을 쓸 수 있게
**팀 예산**을 설정합니다.

> ⚠️ **팀 예산을 설정하지 않으면 모든 모델 호출이 `429 Budget limit exceeded` 로 차단됩니다.**
> "예산이 정해지지 않은 팀은 막는다" 가 이 게이트웨이의 기본 정책입니다.

## 4-1. 사용자 등록 방식 이해하기

| 단계 | 어디서 | 무엇이 일어나나 |
|---|---|---|
| ① Cognito 사용자 만들기 | AWS (관리자) | 로그인할 수 있는 계정이 생김. 그룹 = 팀 |
| ② 처음으로 키 발급 | 사용자 PC (`gateway-cli`) | **이때 게이트웨이 DB 에 사용자가 등록**되고 팀에 배정됨 |
| ③ 관리 콘솔 로그인 | 브라우저 | ②를 거친 사용자만 들어갈 수 있음 |

②를 건너뛰고 관리 콘솔에 로그인하면 *"This account is not registered in the gateway"* 가 나옵니다.
관리자도 마찬가지입니다.

## 4-2. Cognito 에 관리자 만들기

리포 루트에서 (Windows 는 Git Bash):

```bash
cd deployment/terraform/environments/llm-gateway-prod
POOL=$(terraform output -raw cognito_user_pool_id)
ADMIN=you@example.com            # terraform.tfvars 의 admin_emails 와 같은 주소
cd ../../../..

aws cognito-idp admin-create-user --user-pool-id "$POOL" --username "$ADMIN" \
  --user-attributes Name=email,Value="$ADMIN" Name=email_verified,Value=true \
  --desired-delivery-mediums EMAIL

aws cognito-idp admin-add-user-to-group --user-pool-id "$POOL" --username "$ADMIN" --group-name ClaudeAdmin
aws cognito-idp admin-add-user-to-group --user-pool-id "$POOL" --username "$ADMIN" --group-name Claude_Default
```

- `$ADMIN` 주소로 **임시 비밀번호 메일**이 갑니다(발신: `no-reply@verificationemail.com`). 스팸함도 확인하세요.
- `ClaudeAdmin` = 관리자 권한, `Claude_Default` = 소속 팀(`terraform.tfvars` 의 `cognito_groups` 중 하나).
  `Claude_` 로 시작하는 팀 그룹이 하나도 없으면 로그인이 거부됩니다.

> Cognito 기본 메일 발송은 하루 약 50통으로 제한됩니다. 사용자가 많으면 Cognito 를 SES 와 연결하세요.

## 4-3. 관리자 PC 에서 처음 키 발급 (= 게이트웨이에 등록)

관리자 PC 도 일반 사용자와 같은 **한 줄 설치**로 연결합니다. 로그인 직후 키를 한 번 발급받는 순간 게이트웨이에 등록됩니다.

| OS | 명령 |
|---|---|
| Windows (PowerShell, 관리자 권한 아님) | `irm https://llm-api.<도메인>/install.ps1 \| iex` |
| macOS / Linux | `curl -fsSL https://llm-api.<도메인>/install.sh \| bash` |

브라우저가 열리면 4-2 에서 만든 계정과 **임시 비밀번호**로 로그인하고, 새 비밀번호를 정합니다.
4단계에 `로그인 + 키 발급 OK (게이트웨이에 사용자 등록됨)` 이 나오면 등록된 것입니다.
자세한 화면과 OS 별 설명은 [5. 사용자 PC 연결](05-connect-claude-code.md)에 있습니다.

> 이 PC 의 Claude Code 를 게이트웨이로 바꾸고 싶지 않다면(예: 배포 작업용 PC), 설치가 끝난 뒤
> `irm https://llm-api.<도메인>/uninstall.ps1 | iex` 로 되돌리세요. 게이트웨이에 한 번 등록된 계정은 그대로 남습니다.

## 4-4. 관리 콘솔 로그인

브라우저로 `https://llm-admin.<도메인>` 에 접속해 같은 계정으로 로그인합니다. 대시보드가 보이면 성공입니다.

| 메뉴 | 하는 일 |
|---|---|
| 대시보드 | 전체 사용량·비용, 모델/앱(client)별 비중 |
| API Keys | 발급된 키 조회·폐기 |
| 예산 관리 | 팀/사용자/앱별 월 예산 |
| 모델 관리 | 모델 켜기/끄기, 단가 |
| Rate Limits | 분당 요청·토큰 제한 |
| 사용자/팀 | 사용자 목록, 팀 배정 |
| 모니터링 | 최근 오류·지연, 호출 로그 감사 |
| BI Insight | 자연어로 사용량 질문 (BI 챗) |

## 4-5. 팀 예산 설정 (필수)

1. **예산 관리** 메뉴로 갑니다.
2. 팀 목록에서 팀(예: `Default`)을 고르고 **예산 설정**을 누릅니다.
3. **최대 예산 (USD)** 에 월 한도를 넣고 정책을 고릅니다.
   - **하드 차단**: 한도를 넘으면 요청 차단 (권장)
   - **경고만**: 넘어도 쓰되 알림만
   - **쓰로틀링**: 임계치를 넘으면 분당 요청 수를 줄임
4. 저장합니다.

> 팀은 사용자가 처음 키를 발급받을 때 Cognito 그룹 이름(`Claude_<팀>`)으로 자동으로 만들어집니다.
> 그래서 4-3 을 마친 뒤에야 예산 관리 화면에 팀이 보입니다.

API 로 하고 싶다면(자동화용): `PUT https://llm-api.<도메인>/admin/budgets/team/{team_id}`
본문 `{"max_budget_usd":"500","policy":"HARD_BLOCK"}` — 관리 콘솔 로그인 토큰이 필요합니다.

## 4-6. 사용자 추가하기

사용자마다 4-2 의 `admin-create-user` + `admin-add-user-to-group`(팀 그룹만, `ClaudeAdmin` 제외)을 반복하고,
**한 줄 설치 명령**(`irm https://llm-api.<도메인>/install.ps1 | iex`)을 안내하면 됩니다. AWS 콘솔의 Cognito 화면에서 사용자를 만들어도 됩니다.

새 팀을 만들려면 `terraform.tfvars` 의 `cognito_groups` 에 `Claude_<팀>` 을 추가하고 `terraform apply` 하거나,
Cognito 콘솔에서 그룹을 바로 만드세요. 새 팀에도 예산을 설정해야 쓸 수 있습니다.

다음: [5. 사용자 PC 연결](05-connect-claude-code.md)

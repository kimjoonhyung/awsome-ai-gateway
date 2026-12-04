# 2-A. 도메인이 아직 없을 때

게이트웨이는 호스트 3개를 **HTTPS(공개적으로 신뢰되는 인증서)** 로 열어야 합니다.

| 호스트 (기본 이름) | 쓰는 것 | HTTPS 가 꼭 필요한 이유 |
|---|---|---|
| `llm.<도메인>` | Claude Code, Cowork | Cowork(Claude Desktop)는 HTTP·사설 인증서 주소를 거부합니다 |
| `llm-api.<도메인>` | 로그인·키 발급, 한 줄 설치 스크립트 | 키(Virtual Key)가 오가므로 암호화가 필요합니다 |
| `llm-admin.<도메인>` | 관리 콘솔 | Cognito 로그인은 HTTPS 콜백 주소만 받습니다 |

인증서는 AWS 가 무료로 발급(ACM)하지만, **내가 관리하는 도메인 이름**이 있어야 발급받을 수 있습니다.
(로드 밸런서의 기본 주소 `k8s-....elb.amazonaws.com` 에는 인증서를 붙일 수 없습니다.)

도메인이 아직 없다면 아래에서 내 상황에 맞는 방법을 고르세요.

| 내 상황 | 방법 | 사람이 할 일 | 배포 후 DNS 작업 |
|---|---|---|---|
| 회사 도메인(예: `corp.com`)이 있다 | **[방법 1. 하위 도메인 위임 받기](#방법-1-하위-도메인-위임-받기-권장)** (권장) | DNS 팀에 요청 1번 | 자동 |
| 회사 도메인은 있지만 위임은 안 된다고 한다 | **[방법 2. 레코드만 추가 받기](#방법-2-레코드만-추가-받기-외부-dns)** | DNS 팀에 요청 2번 | 수동(CNAME) |
| 회사 도메인을 쓸 수 없다 | **[방법 3. Route 53 에서 도메인 구입](#방법-3-route-53-에서-도메인-구입)** | 결제(연 $15 안팎) | 자동 |
| 도메인을 전혀 쓸 수 없다 | [방법 4. (지원하지 않음) CloudFront 기본 주소](#방법-4-지원하지-않음-cloudfront-기본-주소) | — | — |
| 일단 동작만 확인하고 싶다 | [테스트 전용: HTTP 로 띄우기](#테스트-전용-도메인-없이-http-로-띄우기) | — | 없음 |

> 이 리포에서 실제로 검증한 것은 **"이 AWS 계정의 Route 53 에 도메인이 이미 있는 경우"** 입니다.
> 방법 1·3 은 결국 그 상태를 만드는 절차라 이후 배포는 검증된 경로 그대로입니다. 방법 2 는 문서로만 정리했습니다.

---

## 방법 1. 하위 도메인 위임 받기 (권장)

회사 도메인 전체가 아니라 **게이트웨이용 하위 도메인 하나**(예: `llm.corp.com`)만 이 AWS 계정의 Route 53 으로 넘겨받는 방법입니다.
DNS 팀이 NS 레코드 4줄만 추가하면 되고, 그 아래 레코드(인증서 검증, 호스트 3개)는 배포 스크립트가 전부 자동으로 만듭니다.

### 1) Route 53 에 하위 도메인 호스팅 영역 만들기

콘솔: **Route 53** → **호스팅 영역(Hosted zones)** → **호스팅 영역 생성(Create hosted zone)**
→ 도메인 이름 `llm.corp.com`, 유형 **퍼블릭 호스팅 영역(Public hosted zone)** → 생성.

또는 명령으로(작업 서버나 CloudShell 에서):

```bash
aws route53 create-hosted-zone --name llm.corp.com --caller-reference "llm-$(date +%s)" \
  --query 'DelegationSet.NameServers' --output text
```

생성된 영역의 **NS 레코드 값 4개**를 확인합니다(예: `ns-123.awsdns-45.com.` 등).

```bash
ZONE_ID=$(aws route53 list-hosted-zones-by-name --dns-name llm.corp.com --query 'HostedZones[0].Id' --output text)
aws route53 get-hosted-zone --id "$ZONE_ID" --query 'DelegationSet.NameServers' --output text
```

### 2) DNS 팀에 요청하기

아래를 그대로 보내면 됩니다.

> **제목:** `llm.corp.com` 하위 도메인 위임 요청 (NS 레코드 추가)
>
> 사내 LLM 게이트웨이를 AWS 에서 운영하려고 합니다. 아래 NS 레코드를 `corp.com` 영역에 추가해 주세요.
>
> | 이름 | 유형 | 값 | TTL |
> |---|---|---|---|
> | `llm.corp.com` | NS | `ns-123.awsdns-45.com.` | 3600 |
> | `llm.corp.com` | NS | `ns-678.awsdns-90.net.` | 3600 |
> | `llm.corp.com` | NS | `ns-1234.awsdns-56.org.` | 3600 |
> | `llm.corp.com` | NS | `ns-1789.awsdns-01.co.uk.` | 3600 |
>
> 이 하위 도메인 아래에는 `gw.llm.corp.com`, `admin.llm.corp.com`, `api.llm.corp.com` 세 개의 공개 HTTPS 주소와
> 인증서(ACM) 검증용 레코드만 만듭니다. `corp.com` 의 다른 레코드에는 영향이 없습니다.

(값은 1) 에서 확인한 4개로 바꿉니다.)

### 3) 위임이 됐는지 확인

```bash
dig +short NS llm.corp.com            # 1) 의 4개 값이 나오면 완료
# dig 가 없으면: nslookup -type=NS llm.corp.com
```

DNS 팀이 추가한 뒤 보통 몇 분~1시간 안에 보입니다. **위임이 확인된 다음에** 3단계 배포를 시작하세요
(위임 전에 배포하면 인증서 발급이 끝나지 않아 `install-eks.sh` 가 20분 기다린 뒤 실패합니다).

### 4) terraform.tfvars

```hcl
domain_name = "llm.corp.com"
hostname_prefixes = {
  gateway   = "gw"      # → gw.llm.corp.com
  admin_ui  = "admin"   # → admin.llm.corp.com
  admin_api = "api"     # → api.llm.corp.com
}
use_route53 = true
```

> 기본 접두사(`llm`, `llm-admin`, `llm-api`)를 그대로 두면 `llm.llm.corp.com` 처럼 반복되니, 위처럼 짧게 바꾸는 것을 권합니다.
> 이후 가이드의 `llm.<도메인>` / `llm-api.<도메인>` / `llm-admin.<도메인>` 은 각각 `gw.` / `api.` / `admin.` 으로 읽으세요.
> (사용자 한 줄 설치 명령: `irm https://api.llm.corp.com/install.ps1 | iex`)

이제 [3. 배포](03-deploy.md)를 그대로 진행하면 됩니다.

---

## 방법 2. 레코드만 추가 받기 (외부 DNS)

회사 DNS(사내 DNS, 가비아, Cloudflare 등)를 그대로 쓰고, 필요한 레코드를 DNS 팀이 직접 넣는 방법입니다.
**DNS 팀 요청이 두 번** 필요하고, 그 사이에 배포가 멈춰서 기다립니다.

### terraform.tfvars

```hcl
domain_name = "corp.com"          # 회사 도메인
hostname_prefixes = {
  gateway   = "llm"               # → llm.corp.com
  admin_ui  = "llm-admin"
  admin_api = "llm-api"
}
use_route53 = false               # ← Route 53 을 쓰지 않는다
```

### 순서

1. [3-3](03-deploy.md#3-3-인프라-만들기-terraform) 의 `terraform apply` 를 합니다. 인증서는 "검증 대기" 상태로 만들어집니다.
2. **첫 번째 요청 — 인증서 검증용 CNAME 3개**
   ```bash
   cd deployment/terraform/environments/llm-gateway-prod
   terraform output -json acm_validation_records
   ```
   ```json
   [{"name":"_abc123.llm.corp.com.","type":"CNAME","value":"_def456.xxxx.acm-validations.aws."}, ...]
   ```
   이 3줄(`name` → `value`, 유형 CNAME)을 DNS 팀에 추가해 달라고 요청합니다.
3. 인증서가 **발급됨(ISSUED)** 이 될 때까지 기다립니다(레코드 추가 후 보통 5~30분).
   ```bash
   aws acm describe-certificate --certificate-arn "$(terraform output -raw acm_certificate_arn)" \
     --query Certificate.Status --output text
   ```
4. [3-4](03-deploy.md#3-4-컨테이너-이미지-빌드-aws-codebuild) ~ [3-6](03-deploy.md#3-6-서비스-배포--dns-install-ekssh) 을 진행합니다.
   `install-eks.sh` 는 끝에서 Route 53 대신 아래처럼 **추가할 레코드를 출력**합니다.
   ```
   ⚠  외부 DNS 사용 중 — 아래 3개 CNAME 을 직접 추가하세요:
       llm.corp.com        CNAME  k8s-llmgatewayprod-xxxx.ap-northeast-2.elb.amazonaws.com
       llm-admin.corp.com  CNAME  k8s-llmgatewayprod-xxxx.ap-northeast-2.elb.amazonaws.com
       llm-api.corp.com    CNAME  k8s-llmgatewayprod-xxxx.ap-northeast-2.elb.amazonaws.com
   ```
5. **두 번째 요청 — 호스트 CNAME 3개** 를 DNS 팀에 요청합니다.
6. 추가된 뒤 [3-7 확인](03-deploy.md#3-7-확인) 의 `curl` 이 200 을 돌려주면 완료입니다.

> 로드 밸런서 주소(`k8s-...elb.amazonaws.com`)는 게이트웨이를 지웠다 다시 설치하면 바뀝니다. 그때는 5번을 다시 요청해야 합니다.
> 회사 DNS 가 도메인 최상위(`corp.com` 자체)에 CNAME 을 허용하지 않는 것은 문제가 되지 않습니다 — 여기서는 하위 이름만 씁니다.

---

## 방법 3. Route 53 에서 도메인 구입

회사 도메인을 쓸 수 없다면 이 AWS 계정에서 도메인을 하나 사는 것이 가장 간단합니다. 구입하면 Route 53 호스팅 영역이
**자동으로** 만들어지므로, 이후는 이 리포가 검증한 경로와 똑같습니다.

1. 콘솔 **Route 53** → **도메인 등록(Register domains)** → 원하는 이름 검색(예: `mycompany-llm.com`).
2. 사용 가능하면 장바구니 → 기간 1년, **자동 갱신** 선택 → 연락처 입력 → 결제.
   (요금은 최상위 도메인마다 다릅니다. `.com` 기준 연 $15 안팎. 콘솔에 표시되는 금액을 확인하세요.)
3. 등록 완료 메일(확인 링크 포함)을 받아 연락처 이메일을 **확인**합니다. 확인하지 않으면 도메인이 정지될 수 있습니다.
4. **호스팅 영역** 에 그 도메인이 생겼는지 확인한 뒤, `terraform.tfvars` 에 `domain_name = "mycompany-llm.com"`, `use_route53 = true`.

> 등록 완료까지 보통 수 분~수십 분, 일부 도메인은 더 걸립니다. 도메인 구입은 AWS Organizations 의 정책(SCP)으로 막혀 있을 수 있으니
> 클라우드 담당자에게 먼저 확인하세요.

---

## 방법 4. (지원하지 않음) CloudFront 기본 주소

각 호스트 앞에 CloudFront 를 두면 `https://d1234abcd.cloudfront.net` 같은 AWS 주소로 HTTPS 를 쓸 수 있습니다.
원본 프로젝트가 개발 중에 썼던 방식이지만 이 리포는 **지원하지 않습니다**. 이유:

- 호스트 3개가 각각 다른 CloudFront 주소가 되어 로드 밸런서를 3개로 나눠야 합니다.
- CloudFront 는 원본 서버의 첫 응답을 기본 **60초**만 기다립니다. 긴 추론·웹서치 요청이 끊길 수 있습니다(상향 요청 시 최대 180초).
- 나중에 도메인을 붙이면 모든 사용자 PC 를 다시 설정해야 합니다.

정말 필요하다면 방법 1~3 중 하나를 쓸 수 있을 때까지 아래 테스트 모드로 기능만 확인하는 것을 권합니다.

---

## 테스트 전용: 도메인 없이 HTTP 로 띄우기

`terraform.tfvars` 에 `domain_name = ""` 로 두면 인증서·DNS 없이 로드 밸런서 주소로 **HTTP** 만 엽니다.

```bash
kubectl get ingress -n llm-gateway      # ADDRESS 열의 k8s-....elb.amazonaws.com
curl -s http://<그 주소>/health
```

| 기능 | HTTP 모드에서 |
|---|---|
| 게이트웨이 상태 확인(`/health`) | ✅ |
| Claude Code | ⚠️ 동작은 하지만 키가 **암호화 없이** 오갑니다 — 사내망 시험용으로만 |
| 한 줄 설치 스크립트 | ❌ (HTTPS 주소를 전제로 만들어집니다) |
| Cowork | ❌ (앱이 HTTP 를 거부) |
| 관리 콘솔 로그인(SSO) | ❌ (Cognito 가 HTTPS 콜백만 허용) |

> 원본 스크립트는 도메인이 없을 때 관리 콘솔 주소를 ALB 주소로 자동 설정합니다. 이 리포에서는 도메인 모드만 검증했으니,
> HTTP 모드는 "게이트웨이가 뜨는지" 확인하는 용도로만 쓰고, 도메인이 준비되면 `domain_name` 을 넣고
> `terraform apply` → `install-eks.sh` 를 다시 실행하세요.

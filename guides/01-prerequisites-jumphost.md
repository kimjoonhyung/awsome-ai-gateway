# 1. 작업 서버(점프 호스트)에서 배포하기 — VDI · 사내 PC 권장

회사 VDI 나 보안이 강한 사내 PC 는 보통 **관리자 권한이 없고**, **프로그램 설치가 막혀 있고**, **사내 프록시** 때문에
terraform·helm 같은 도구가 인터넷에서 파일을 받지 못합니다. 이럴 때는 내 PC 에서 배포하지 말고,
**AWS 안에 배포 전용 작업 서버(EC2)를 하나 만들고 브라우저로 접속해서** 배포하는 것이 가장 쉽고 확실합니다.

```
 VDI / 사내 PC                         AWS 계정 (예: 서울 리전)
 ┌──────────────────┐                  ┌───────────────────────────────────────────────┐
 │ 웹 브라우저       │  HTTPS(443)      │  AWS 콘솔 ── Session Manager ──▶ 작업 서버(EC2) │
 │ (AWS 콘솔 로그인) │ ───────────────▶ │                                 terraform,     │
 └──────────────────┘                  │                                 helm, kubectl…  │
   설치할 것: 없음                       │                                    │           │
                                       │                                    ▼           │
                                       │           VPC·EKS·Aurora… (게이트웨이 배포)     │
                                       └───────────────────────────────────────────────┘
```

- **VDI 에는 아무것도 설치하지 않습니다.** 브라우저로 AWS 콘솔에 로그인할 수만 있으면 됩니다.
- 작업 서버에는 **열린 포트가 없습니다**(SSH 키·보안 그룹 인바운드 규칙 없음). 접속은 AWS 콘솔의 **Session Manager** 로만 합니다.
- 배포 도구(terraform, helm, kubectl, jq, uv, git, python3, tmux)는 서버가 처음 켜질 때 **자동으로 설치**됩니다.
- 서버에 **배포 권한(IAM 역할)** 이 붙어 있어 `aws configure` 로 키를 넣을 필요가 없습니다.
- 비용: `t3.small` 기준 월 약 $20 안팎(추정). 쓰지 않을 때 **인스턴스 중지**하면 디스크 요금(30GB, 월 약 $3)만 남습니다.

> 이 문서의 절차는 실제로 작업 서버를 만들고, 그 서버에서 `terraform plan` · 이미지 빌드 · `install-eks.sh` 까지 실행해 검증했습니다.
> AWS 콘솔의 메뉴 이름은 언어 설정(한국어/영어)에 따라 조금 다를 수 있어 영어 이름을 괄호로 함께 적었습니다.

---

## 1-1. 준비물

- AWS 콘솔에 로그인할 수 있는 계정. 아래를 만들 수 있는 권한이 있어야 합니다:
  CloudFormation 스택, IAM 역할, EC2, VPC (보통 관리자 권한)
- 배포할 **리전**을 정해 두세요. 이 가이드는 서울(`ap-northeast-2`) 기준입니다.
- 이 리포의 `deployment/jumphost/jumphost.yaml` 파일 (작업 서버를 만드는 CloudFormation 템플릿)
  - GitHub 에서 파일을 열고 **Raw** → 브라우저에서 **다른 이름으로 저장** 하면 됩니다.
  - VDI 에서 파일 저장이 막혀 있다면 [1-2 의 방법 B (CloudShell)](#방법-b-cloudshell-에서-명령으로-만들기-파일-다운로드가-막힌-경우) 를 쓰세요.

## 1-2. 작업 서버 만들기

### 방법 A. 콘솔에서 클릭으로 만들기 (권장)

1. AWS 콘솔 오른쪽 위에서 **리전을 서울(아시아 태평양(서울))** 로 바꿉니다.
2. 상단 검색창에 **CloudFormation** 을 입력해 들어갑니다.
3. **스택 생성(Create stack)** → **새 리소스 사용(표준)(With new resources (standard))** 을 누릅니다.
4. **기존 템플릿 선택(Choose an existing template)** → **템플릿 파일 업로드(Upload a template file)** →
   **파일 선택** 에서 `jumphost.yaml` 을 고르고 **다음(Next)**.
5. **스택 이름(Stack name)** 에 `llm-gateway-jumphost` 를 입력합니다.
   **파라미터(Parameters)** 는 전부 기본값 그대로 두면 됩니다.

   | 파라미터 | 기본값 | 바꿀 때 |
   |---|---|---|
   | `InstanceType` | `t3.small` | 보통 그대로 |
   | `SubnetId` / `VpcId` | 비움 | 비워 두면 작업 서버 전용 작은 VPC 를 새로 만듭니다(VPC 1개 사용). 기존 서브넷을 쓰려면 두 값을 함께 넣습니다(인터넷으로 나갈 수 있는 서브넷이어야 함) |
   | `AdminPolicyArn` | `AdministratorAccess` | 조직이 정한 배포용 정책이 있으면 그 ARN |
   | `RepoUrl` | 비움 | 리포 주소를 넣으면 서버가 미리 clone 해 둡니다(공개 리포일 때) |

6. **다음(Next)** → 스택 옵션 화면은 그대로 두고 **다음(Next)**.
7. 맨 아래 **"AWS CloudFormation에서 사용자 지정 이름으로 IAM 리소스를 생성할 수 있음을 승인합니다"**
   (I acknowledge that AWS CloudFormation might create IAM resources with custom names) 에 체크하고 **제출(Submit)**.
8. 상태가 **CREATE_COMPLETE** 가 될 때까지 2~3분 기다립니다(새로고침 버튼).
9. **출력(Outputs)** 탭에서 아래 세 값을 확인합니다.

   | 출력 | 쓰는 곳 |
   |---|---|
   | `InstanceId` | 작업 서버 ID (`i-0...`) |
   | `ConnectUrl` | 누르면 바로 브라우저 터미널이 열립니다 |
   | `RoleArn` | **[2단계](02-configure.md) `terraform.tfvars` 의 `eks_access_entries`** 에 넣을 ARN |

### 방법 B. CloudShell 에서 명령으로 만들기 (파일 다운로드가 막힌 경우)

CloudShell 은 AWS 콘솔 안에서 열리는 브라우저 터미널입니다. 내 PC 에 파일을 받을 필요가 없습니다.

1. AWS 콘솔 위쪽 막대의 **CloudShell 아이콘(`>_`)** 을 누릅니다(리전이 서울인지 확인).
2. 템플릿 파일을 받습니다. 이 리포는 **비공개**라서 GitHub 토큰(1-5 의 Personal access token, Contents: Read-only)이 필요합니다.
   ```bash
   read -s -p "GitHub token: " GITHUB_TOKEN; echo        # 붙여넣고 Enter (화면에 안 보임)
   curl -fsSL -H "Authorization: Bearer $GITHUB_TOKEN" -H "Accept: application/vnd.github.raw" \
     -o jumphost.yaml "https://api.github.com/repos/kimjoonhyung/awsome-ai-gateway/contents/deployment/jumphost/jumphost.yaml?ref=main"
   head -3 jumphost.yaml                                  # AWSTemplateFormatVersion 이 보이면 정상
   ```
   > 리포가 **공개**라면 토큰 없이: `curl -fsSLo jumphost.yaml https://raw.githubusercontent.com/kimjoonhyung/awsome-ai-gateway/main/deployment/jumphost/jumphost.yaml`
3. 스택을 만듭니다.
   ```bash
   aws cloudformation create-stack --stack-name llm-gateway-jumphost \
     --template-body file://jumphost.yaml --capabilities CAPABILITY_NAMED_IAM
   aws cloudformation wait stack-create-complete --stack-name llm-gateway-jumphost
   aws cloudformation describe-stacks --stack-name llm-gateway-jumphost \
     --query 'Stacks[0].Outputs[].[OutputKey,OutputValue]' --output table
   ```

## 1-3. 작업 서버에 접속하기

접속 방법은 두 가지입니다. **VDI 에 아무것도 설치할 수 없다면 방법 A(브라우저)** 를 쓰세요.

| | 방법 A. 브라우저(AWS 콘솔) | 방법 B. 명령줄(AWS CLI) |
|---|---|---|
| VDI 에 필요한 것 | 웹 브라우저 | AWS CLI v2 + Session Manager plugin |
| 관리자 권한 | 필요 없음 | 필요 없음 (plugin 을 사용자 폴더에 두는 방법, 아래) |
| 좋은 점 | 설치 없음 | 내 터미널에서 복사·붙여넣기가 편함 |

### 방법 A. 브라우저로 접속

1. 스택 **출력(Outputs)** 의 `ConnectUrl` 을 누릅니다.
   (또는 **EC2** 콘솔 → **인스턴스** → `llm-gateway-jumphost` 선택 → **연결(Connect)** → **Session Manager** 탭 → **연결(Connect)**)
2. 브라우저 탭에 검은 터미널이 열립니다. 처음에는 단순한 `sh` 이므로 **먼저 아래 두 줄을 입력**하세요.
   ```bash
   bash -l
   cd ~
   ```
3. 도구 설치가 끝났는지 확인합니다. 서버가 켜지고 **약 5분** 걸립니다.
   ```bash
   cat /var/local/llm-gateway-jumphost.ready      # "READY 2026-..." 이 나오면 완료
   terraform version | head -1; helm version --short; kubectl version --client | head -1
   aws sts get-caller-identity --query Arn --output text
   ```
   실측 출력:
   ```
   READY 2026-12-04T02:58:24+00:00
   Terraform v1.17.3
   v3.22.1+gd6c1a0e
   Client Version: v1.37.3
   arn:aws:sts::123456789012:assumed-role/llm-gateway-jumphost-role/i-0123456789abcdef0
   ```
   > `No such file or directory` 가 나오면 아직 설치 중입니다. 1~2분 뒤 다시 확인하세요.
   > 10분이 지나도 없으면 `sudo tail -30 /var/log/llm-gateway-jumphost.log` 로 설치 로그를 보세요.

**브라우저 터미널 사용 팁**

| 하고 싶은 것 | 방법 |
|---|---|
| 붙여넣기 | `Ctrl+Shift+V`, 또는 마우스 오른쪽 → 붙여넣기 (브라우저마다 다름) |
| 복사 | 마우스로 드래그하면 복사됩니다(`Ctrl+Shift+C` 도 가능) |
| 다시 접속 | 탭을 닫았다면 1-3 의 1번부터 다시. 서버의 파일은 그대로 남아 있습니다 |
| 세션 종료 | 오른쪽 위 **종료(Terminate)** |

### 방법 B. 명령줄로 접속 (`aws ssm start-session`)

VDI(또는 내 PC)에 **AWS CLI v2** 가 있고 AWS 자격증명(`aws configure` 또는 `aws sso login`)이 설정돼 있을 때 씁니다.
AWS CLI 가 작업 서버와 통신하려면 **Session Manager plugin** 이 추가로 필요합니다.

**① Session Manager plugin 설치**

| OS | 설치 |
|---|---|
| **Windows — 관리자 권한 없음** (VDI) | 아래 PowerShell 명령. 설치 프로그램 대신 실행 파일 하나를 사용자 폴더에 둡니다 |
| Windows — 관리자 권한 있음 | `winget install --id Amazon.SessionManagerPlugin -e` (UAC 확인 창에서 '예') |
| macOS | `brew install --cask session-manager-plugin` |
| Linux (Amazon Linux/RHEL) | `sudo dnf install -y https://s3.amazonaws.com/session-manager-downloads/plugin/latest/linux_64bit/session-manager-plugin.rpm` |
| Linux (Ubuntu/Debian) | `curl -fsSLo /tmp/smp.deb https://s3.amazonaws.com/session-manager-downloads/plugin/latest/ubuntu_64bit/session-manager-plugin.deb && sudo dpkg -i /tmp/smp.deb` |

Windows 관리자 권한 없이 설치 (PowerShell):

```powershell
$dir = "$env:USERPROFILE\bin"
New-Item -ItemType Directory -Force $dir | Out-Null
Invoke-WebRequest https://s3.amazonaws.com/session-manager-downloads/plugin/latest/windows/SessionManagerPlugin.zip -OutFile "$env:TEMP\smp.zip"
Expand-Archive "$env:TEMP\smp.zip" "$env:TEMP\smp" -Force
Expand-Archive "$env:TEMP\smp\package.zip" "$env:TEMP\smp\pkg" -Force
Copy-Item "$env:TEMP\smp\pkg\bin\session-manager-plugin.exe" $dir -Force
# 사용자 PATH 에 추가 (한 번만). 그다음 PowerShell 을 새로 연다.
[Environment]::SetEnvironmentVariable("Path", [Environment]::GetEnvironmentVariable("Path","User") + ";$dir", "User")
```

새 PowerShell 에서 확인: `session-manager-plugin --version` → `1.2.896.0` 처럼 버전이 나오면 됩니다.
(Windows 설치 프로그램 `install.bat` 은 관리자 권한이 없으면 `Current permissions are inadequate` 로 멈춥니다 — 실측.
 위 방법은 그 안의 `session-manager-plugin.exe` 만 꺼내 쓰는 것이고, AWS CLI 는 PATH 에서 이 파일을 찾습니다.)

**② 접속**

```bash
# 작업 서버 ID 확인 (스택 출력 InstanceId 와 같다)
aws cloudformation describe-stacks --stack-name llm-gateway-jumphost --region ap-northeast-2 \
  --query "Stacks[0].Outputs[?OutputKey=='InstanceId'].OutputValue" --output text

# 접속 — 브라우저 방식과 같은 ssm-user 로 들어간다
aws ssm start-session --target i-0123456789abcdef0 --region ap-northeast-2
```

들어가면 방법 A 와 똑같이 `bash -l` → `cd ~` 부터 시작합니다. 나올 때는 `exit` 를 두 번(bash, sh).

> 명령 하나만 실행하고 바로 나오고 싶을 때(점검용, 실측):
> ```bash
> aws ssm start-session --target i-0123456789abcdef0 --region ap-northeast-2 \
>   --document-name AWS-StartNonInteractiveCommand \
>   --parameters '{"command":["bash -lc \"cat /var/local/llm-gateway-jumphost.ready; terraform version | head -1\""]}'
> ```
> ```
> Starting session with SessionId: ...
> READY 2026-12-04T02:58:24+00:00
> Terraform v1.17.3
> Exiting session with sessionId: ...
> ```
> (Windows PowerShell 에서는 따옴표 처리가 달라 이 예시가 그대로 동작하지 않을 수 있습니다. Git Bash 또는 대화형 접속을 쓰세요.)

### 접속하는 사람에게 필요한 IAM 권한

콘솔·CLI 어느 쪽이든 접속하는 사람(IAM 사용자/역할)에게 아래 권한이 필요합니다. 관리자 권한이면 이미 있습니다.
작업 서버만 접속하게 좁히려면 `Resource` 의 인스턴스 ID 를 바꿔서 쓰세요.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "StartSessionOnJumphost",
      "Effect": "Allow",
      "Action": "ssm:StartSession",
      "Resource": [
        "arn:aws:ec2:ap-northeast-2:<계정ID>:instance/<작업 서버 ID>",
        "arn:aws:ssm:ap-northeast-2::document/SSM-SessionManagerRunShell",
        "arn:aws:ssm:ap-northeast-2::document/AWS-StartNonInteractiveCommand"
      ]
    },
    {
      "Sid": "ManageOwnSessions",
      "Effect": "Allow",
      "Action": ["ssm:TerminateSession", "ssm:ResumeSession"],
      "Resource": "arn:aws:ssm:*:*:session/${aws:username}-*"
    },
    {
      "Sid": "ConsoleListing",
      "Effect": "Allow",
      "Action": ["ssm:DescribeSessions", "ssm:GetConnectionStatus", "ssm:DescribeInstanceInformation",
                 "ssm:DescribeInstanceProperties", "ec2:DescribeInstances", "cloudformation:DescribeStacks"],
      "Resource": "*"
    }
  ]
}
```

> SSO(IAM Identity Center) 역할로 로그인했다면 세션 ID 가 `${aws:username}` 이 아니라 역할 세션 이름으로 시작하므로,
> 두 번째 문의 `Resource` 를 `arn:aws:ssm:*:*:session/*` 로 넓히세요.

## 1-4. 긴 작업은 반드시 tmux 안에서

Session Manager 세션은 **20분 동안 입력이 없으면 끊기고**, 그 안에서 돌던 명령도 함께 멈춥니다.
`terraform apply`(25~35분), `install-eks.sh`(15~20분) 같은 긴 작업은 **tmux** 안에서 실행하세요.
tmux 안의 작업은 세션이 끊겨도 서버에서 계속 돌아갑니다.

```bash
tmux new -s deploy        # 처음: 'deploy' 라는 작업 창을 만들고 들어간다
# ... 여기서 terraform apply 같은 긴 명령을 실행 ...

# 세션이 끊겼거나 창을 닫았다면, 다시 접속한 뒤:
bash -l
tmux attach -t deploy     # 하던 작업 화면으로 돌아간다
```

| tmux 조작 | 키 |
|---|---|
| 작업을 둔 채로 빠져나오기 | `Ctrl+b` 를 누르고 손을 뗀 뒤 `d` |
| 화면 위로 스크롤 | `Ctrl+b` 를 누르고 `[` → 방향키/PageUp, 끝내려면 `q` |
| 작업 창 목록 | `tmux ls` |

## 1-5. 리포 받기

```bash
cd ~
git clone https://github.com/kimjoonhyung/awsome-ai-gateway.git
cd awsome-ai-gateway
```

이 리포는 **비공개**라서 clone 할 때 아래처럼 묻습니다.

```
Username for 'https://github.com': <GitHub 아이디>
Password for 'https://<GitHub 아이디>@github.com': <Personal access token 붙여넣기 — 화면에 안 보이는 게 정상>
```

- **비밀번호 자리에는 GitHub 비밀번호가 아니라 Personal access token** 을 넣습니다.
  만드는 곳: GitHub → **Settings** → **Developer settings** → **Personal access tokens** → **Fine-grained tokens** →
  **Generate new token** → Repository access 에서 이 리포 선택 → Permissions 의 **Contents: Read-only** → 생성 후 값 복사.
- 토큰은 작업 서버에 저장되지 않습니다(다음 `git pull` 때 다시 묻습니다). 매번 입력이 번거로우면
  `git config --global credential.helper 'cache --timeout=28800'` 로 8시간만 기억하게 할 수 있습니다.
- 스택 파라미터 `RepoUrl` 은 **공개 리포일 때만** 동작합니다(비공개 리포는 서버가 인증 없이 받을 수 없음). 비공개면 비워 두고 위처럼 받으세요.
- 리포를 고객사 GitHub 등으로 복사해 쓴다면 그 주소로 바꾸세요.

## 1-6. 이후 단계는 "Linux" 기준으로

작업 서버는 Amazon Linux 입니다. 이후 가이드에서:

- **Python 명령은 `python3`** 를 씁니다(가이드의 `py` → `python3`).
- `aws configure` 는 **하지 않습니다** — 서버의 역할 권한을 씁니다.
- [2단계](02-configure.md) `terraform.tfvars` 의 **EKS 관리자(`eks_access_entries`)에는 1-2 의 `RoleArn`** 을 넣습니다
  (`aws sts get-caller-identity` 에 나오는 `assumed-role/...` 이 아니라 `arn:aws:iam::<계정>:role/llm-gateway-jumphost-role`).
- 파일 편집은 `nano` 가 쉽습니다: `nano deployment/terraform/environments/llm-gateway-prod/terraform.tfvars`
  (저장 `Ctrl+O` → Enter, 나가기 `Ctrl+X`)
- [3단계](03-deploy.md)의 `terraform apply`, `install-eks.sh` 는 **1-4 의 tmux 안에서** 실행하세요.

[Bedrock 모델 확인](01-prerequisites-windows.md#bedrock-모델-확인)과 [할당량 확인](01-prerequisites-windows.md#할당량-확인) 명령은
작업 서버에서 그대로 실행하면 됩니다.

다음: [2. 설정 파일 작성](02-configure.md)

---

## 1-7. 방화벽·프록시 허용 목록

**포트는 모두 TCP 443(HTTPS / WSS) 나가는 방향(outbound)만** 필요합니다. 작업 서버로 들어오는 포트(SSH 22 등)는 **하나도 열지 않습니다.**
`<리전>` 은 배포 리전(예: `ap-northeast-2`)입니다.

### ① VDI → AWS (작업 서버 접속)

| 용도 | 주소 | 포트 |
|---|---|---|
| AWS 콘솔 로그인 | `signin.aws.amazon.com`, `*.signin.aws.amazon.com` | 443 |
| AWS 콘솔 화면 | `console.aws.amazon.com`, `*.console.aws.amazon.com`, `*.awsstatic.com` | 443 |
| (SSO 를 쓰는 경우) IAM Identity Center | `*.awsapps.com`, `portal.sso.<리전>.amazonaws.com`, `oidc.<리전>.amazonaws.com` | 443 |
| **Session Manager API** | `ssm.<리전>.amazonaws.com` | 443 |
| **Session Manager 터미널 통신(WebSocket)** | `ssmmessages.<리전>.amazonaws.com` (`wss://`) | 443 |
| (CloudShell 을 쓰는 경우) | `*.cloudshell.<리전>.aws`, `cloudshell.<리전>.amazonaws.com` | 443 |
| (방법 B) plugin 내려받기 — 한 번만 | `s3.amazonaws.com` (`/session-manager-downloads/...`) | 443 |

- `ssm.` · `ssmmessages.` 두 주소는 `aws ssm start-session --debug` 로 실제 연결을 확인한 값입니다. 브라우저 터미널도 같은 두 주소를 씁니다.
- 사내 프록시가 **WebSocket(wss)을 막거나 TLS 를 가로채면** 터미널이 열리지 않거나 바로 끊깁니다.
  `ssmmessages.<리전>.amazonaws.com` 을 **TLS 검사 예외**로 넣어 달라고 요청하세요.
- CLI(방법 B)를 사내 프록시 뒤에서 쓴다면 `HTTPS_PROXY=http://<프록시>:<포트>` 를 설정하고,
  프록시가 사내 인증서로 TLS 를 다시 서명한다면 `AWS_CA_BUNDLE=<사내 루트 CA.pem>` 도 설정합니다.

### ② 작업 서버 → 인터넷 (배포 작업)

작업 서버 쪽은 기본 템플릿이 만든 VPC 에서 인터넷으로 바로 나가므로 **보통 아무것도 할 필요가 없습니다.**
기존 서브넷(`SubnetId`)을 지정했고 그 네트워크에 방화벽·프록시가 있다면 아래를 허용하세요.

| 용도 | 주소 | 언제 |
|---|---|---|
| Session Manager (서버 쪽 에이전트) | `ssm.<리전>.amazonaws.com`, `ssmmessages.<리전>.amazonaws.com`, `ec2messages.<리전>.amazonaws.com` | 항상 |
| AWS API 전반 | `*.amazonaws.com` (EKS·ECR·S3·IAM·STS·RDS·ElastiCache·Route 53·ACM·Secrets Manager·KMS·CodeBuild·CloudFormation·Lambda·Bedrock·AgentCore·Cognito·CloudWatch 등. `us-east-1` 의 AgentCore 웹서치 포함) | 배포 중 |
| EKS 클러스터 API (kubectl·helm) | `*.<리전>.eks.amazonaws.com` | 배포 중 |
| Amazon Linux 패키지 | `cdn.amazonlinux.com`, `al2023-repos-<리전>-*.s3.dualstack.<리전>.amazonaws.com` | 서버 처음 켤 때 |
| Terraform 본체·프로바이더·모듈 | `checkpoint-api.hashicorp.com`, `releases.hashicorp.com`, `registry.terraform.io`, `github.com`, `codeload.github.com` | 서버 처음 켤 때, `terraform init` |
| kubectl | `dl.k8s.io`, `cdn.dl.k8s.io` | 서버 처음 켤 때 |
| Helm 본체 | `raw.githubusercontent.com`, `get.helm.sh` | 서버 처음 켤 때 |
| Helm 차트 저장소 | `aws.github.io`, `charts.external-secrets.io`, `prometheus-community.github.io`, `kubernetes-sigs.github.io`, `github.com`, `objects.githubusercontent.com`, `release-assets.githubusercontent.com` | `terraform apply`, `install-eks.sh` |
| uv · Python 패키지 | `astral.sh`, `github.com`, `objects.githubusercontent.com`, `pypi.org`, `files.pythonhosted.org` | 서버 처음 켤 때, BI 챗 Lambda 빌드, 웹서치 스크립트 |
| 리포 받기 | 리포가 있는 곳 (예: `github.com`) | `git clone` |

> 인터넷이 전혀 없는 **프라이빗 서브넷**에 두려면 Session Manager 용 VPC 엔드포인트(`ssm`, `ssmmessages`, `ec2messages`)만으로는 부족합니다.
> 배포 자체가 위의 외부 주소(Terraform 레지스트리, Helm 차트 등)를 쓰기 때문에 **NAT 또는 프록시를 통한 인터넷 출구**가 있어야 합니다.

### ③ (참고) 게이트웨이를 쓰는 사용자 PC

배포가 끝난 뒤 사용자 PC 가 게이트웨이에 연결할 때 필요한 주소는 이것과 별개입니다 —
[5. 사용자 PC 연결](05-connect-claude-code.md#방화벽프록시-허용-목록-사용자-pc) 을 보세요.

---

## 주의할 점

- **배포는 한 곳에서만 하세요.** 같은 환경을 내 PC 와 작업 서버에서 번갈아 배포하면, BI 챗 Lambda 패키지를 다시 만들면서
  매번 Lambda 2개가 "변경" 으로 잡힙니다(같은 코드라 해롭지는 않습니다).
- **작업 서버 스택을 지웠다가 다시 만들면** IAM 역할이 새로 만들어져, EKS 가 기억하는 권한이 끊깁니다
  (같은 이름이어도 EKS 는 역할의 내부 ID 로 기억합니다). 다시 만든 뒤에는 `terraform apply` 로 access entry 를 다시 만드세요:
  ```bash
  terraform apply     -replace='module.eks.module.eks.aws_eks_access_entry.this["jumphost"]'     -replace='module.eks.module.eks.aws_eks_access_policy_association.this["jumphost_admin"]'
  ```
  (`jumphost` 는 `eks_access_entries` 에 붙인 이름)
- **권한**: 작업 서버의 역할은 기본으로 관리자 권한입니다. 서버에 접속할 수 있는 사람 = 그 권한을 쓸 수 있는 사람이므로,
  Session Manager 접속(`ssm:StartSession`)을 허용할 사람을 IAM 으로 제한하세요. 접속 기록을 남기려면
  Systems Manager → Session Manager → **기본 설정(Preferences)** 에서 CloudWatch Logs / S3 로깅을 켭니다.
- **비용 절약**: 배포가 없는 기간에는 EC2 콘솔에서 인스턴스를 **중지(Stop)** 하세요. 다시 **시작(Start)** 하면 파일·도구가 그대로 있습니다.
- **다 쓴 뒤**: 게이트웨이를 [삭제](08-teardown.md)한 다음 CloudFormation 에서 `llm-gateway-jumphost` 스택을 **삭제**합니다.
  (게이트웨이를 지우기 전에 작업 서버를 먼저 지우면 삭제 작업을 할 곳이 없어집니다.)

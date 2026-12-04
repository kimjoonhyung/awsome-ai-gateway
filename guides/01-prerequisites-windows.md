# 1. 도구 설치 — Windows

> 이 문서의 명령은 **Windows 11 + Git Bash** 에서 실제로 배포하며 검증했습니다.
> macOS 는 [01-prerequisites-macos.md](01-prerequisites-macos.md), Linux 는 [01-prerequisites-linux.md](01-prerequisites-linux.md) 를 보세요.

배포 스크립트는 bash 로 작성돼 있어서, Windows 에서는 **Git Bash** 에서 실행합니다.
PowerShell 은 도구 설치(winget)에만 씁니다.

## 1-1. 도구 설치 (PowerShell)

시작 메뉴에서 PowerShell 을 열고 한 줄씩 실행하세요. 이미 설치된 것은 건너뛰어도 됩니다.

```powershell
winget install --id Git.Git -e                 # Git + Git Bash
winget install --id Amazon.AWSCLI -e           # AWS CLI v2
winget install --id Python.Python.3.12 -e      # Python (py 명령)
winget install --id astral-sh.uv -e            # uv (파이썬 스크립트 실행 도구)
winget install --id Hashicorp.Terraform -e
winget install --id Helm.Helm -e
winget install --id Kubernetes.kubectl -e
winget install --id jqlang.jq -e
```

설치가 끝나면 **열려 있는 터미널을 모두 닫고** 새로 여세요. 새 PATH 는 새 터미널에서만 보입니다.

## 1-2. 설치 확인 (Git Bash)

시작 메뉴에서 **Git Bash** 를 열고:

```bash
aws --version         # aws-cli/2.x
terraform version     # v1.9 이상
helm version --short  # v3.x 또는 v4.x
kubectl version --client
jq --version
py --version          # Python 3.11 이상
uv --version
openssl version       # Git Bash 에 포함
```

> ⚠️ **`python` 대신 `py` 를 쓰세요.** Windows 에는 `python` 이라는 이름의 Microsoft Store 바로가기가
> 기본으로 있어서, 실제 Python 이 아니라 스토어를 엽니다. 이 가이드의 Windows 명령은 모두 `py` 를 씁니다.

> ⚠️ `command not found` 가 나오면 터미널을 다시 열어 보세요. 그래도 안 되면 PowerShell 에서
> `winget list <이름>` 으로 설치 여부를 확인하고, 설치돼 있다면 PC 를 재로그인하세요.

## 1-3. AWS 자격증명

```bash
aws configure          # Access key / Secret / region(ap-northeast-2) / output(json)
# 또는 SSO: aws configure sso && aws sso login

aws sts get-caller-identity
```

`Account` 와 `Arn` 을 메모해 두세요. `Arn` 은 [2단계](02-configure.md)에서 EKS 관리자로 넣습니다.

배포할 리전을 Git Bash 시작 시 항상 쓰도록 등록합니다:

```bash
echo 'export AWS_REGION=ap-northeast-2 AWS_DEFAULT_REGION=ap-northeast-2' >> ~/.bashrc
source ~/.bashrc
```

## 1-4. Git Bash 사용 시 주의 (경로 자동 변환)

Git Bash 는 `/` 로 시작하는 인자를 Windows 경로로 바꿔 버립니다. 예를 들어
`aws logs describe-log-groups --log-group-name-prefix /aws/bedrock` 의 `/aws/bedrock` 이
`C:/Program Files/Git/aws/bedrock` 으로 바뀌어 오류가 납니다.

- 이 리포의 배포 스크립트는 첫 줄에서 `export MSYS_NO_PATHCONV=1` 로 이 문제를 막아 두었습니다.
- 가이드의 명령을 **손으로** 칠 때 `/llm-gateway/...` 같은 인자가 있으면 앞에 `MSYS_NO_PATHCONV=1` 을 붙이세요.
  ```bash
  MSYS_NO_PATHCONV=1 aws secretsmanager describe-secret --secret-id /llm-gateway/prod/app
  ```
- 반대로 `MSYS_NO_PATHCONV=1` 상태에서 Windows 프로그램(jq.exe 등)에 파일 경로를 줄 때는
  `/d/work/...` 대신 `D:/work/...` 처럼 드라이브 문자 형식을 쓰세요.

## 1-5. 리포 받기

```bash
cd /d/work          # 원하는 작업 폴더 (경로에 공백·한글이 없는 곳 권장)
git clone https://github.com/kimjoonhyung/awsome-ai-gateway.git
cd awsome-ai-gateway
```

> 이 리포는 **비공개**입니다. 처음 clone 할 때 GitHub 로그인을 요구합니다.
> - Windows(Git for Windows): 브라우저 로그인 창이 뜹니다(Git Credential Manager). 접근 권한이 있는 GitHub 계정으로 로그인하세요.
> - macOS / Linux: 사용자 이름에 GitHub 아이디, 비밀번호에 **Personal access token** 을 넣습니다
>   (GitHub → Settings → Developer settings → Personal access tokens → Fine-grained, 이 리포 **Contents: Read-only**).
> - 리포를 고객사 GitHub 등으로 복사해 쓴다면 그 주소로 바꾸세요.

## Bedrock 모델 확인

게이트웨이가 쓸 모델이 배포 리전에서 호출되는지 미리 확인합니다(기본: 서울).

```bash
# 리전에서 제공되는 Anthropic 모델과 호출 방식
aws bedrock list-foundation-models --region ap-northeast-2 --by-provider anthropic \
  --query 'modelSummaries[].[modelId,inferenceTypesSupported|join(`,`,@)]' --output text
```

- `ON_DEMAND` 가 있으면 **in-region**(접두사 없는 ID, 예: `anthropic.claude-opus-5`)으로 호출할 수 있습니다.
- `INFERENCE_PROFILE` 만 있으면 `global.` 프로파일(예: `global.anthropic.claude-sonnet-5-5`)로만 호출됩니다.

실제로 한 번씩 불러 봅니다(토큰 몇 개만 씁니다):

```bash
for m in anthropic.claude-opus-5 anthropic.claude-sonnet-5 global.anthropic.claude-sonnet-5-5; do
  echo "== $m"
  aws bedrock-runtime converse --region ap-northeast-2 --model-id "$m" \
    --messages '[{"role":"user","content":[{"text":"Reply with just: ok"}]}]' \
    --inference-config maxTokens=10 --query 'output.message.content[0].text' --output text
done
```

세 줄 모두 `ok` 가 나오면 됩니다. `AccessDeniedException` 이면 Bedrock 콘솔의 **Model access** 에서 모델 사용을 요청하세요.

## 할당량 확인

```bash
aws ec2 describe-vpcs --query 'length(Vpcs)'                                    # 현재 VPC 수
aws service-quotas get-service-quota --service-code vpc --quota-code L-F678F1CE --query Quota.Value   # VPC 한도
aws ec2 describe-addresses --query 'length(Addresses)'                          # 현재 탄력적 IP 수
aws service-quotas get-service-quota --service-code ec2 --quota-code L-0263D0A3 --query Quota.Value   # EIP 한도
```

VPC 는 1개, 탄력적 IP 는 2개의 여유가 있어야 합니다.

다음: [2. 설정 파일 작성](02-configure.md)

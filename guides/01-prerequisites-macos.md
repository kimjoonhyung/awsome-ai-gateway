# 1. 도구 설치 — macOS

> 배포 스크립트와 Terraform·Helm 명령은 OS 와 무관하게 같습니다. 이 문서는 **도구 설치 방법만** macOS 에 맞춘 것입니다.
> (이 리포의 배포 검증은 Windows 에서 했습니다. macOS 에서 다르게 동작하는 부분을 발견하면 이슈로 알려 주세요.)

## 1-1. 도구 설치 (터미널)

[Homebrew](https://brew.sh) 가 없다면 먼저 설치하세요. 그다음:

```bash
brew install awscli helm kubectl jq python@3.12 uv git
brew tap hashicorp/tap && brew install hashicorp/tap/terraform
```

## 1-2. 설치 확인

```bash
aws --version         # aws-cli/2.x
terraform version     # v1.9 이상
helm version --short
kubectl version --client
jq --version
python3 --version     # 3.11 이상
uv --version
openssl version
```

> macOS 에서는 이 가이드의 `py` 명령을 모두 **`python3`** 로 바꿔 실행하세요.

## 1-3. AWS 자격증명

```bash
aws configure          # Access key / Secret / region(ap-northeast-2) / output(json)
# 또는 SSO: aws configure sso && aws sso login

aws sts get-caller-identity
```

`Arn` 을 메모해 두세요([2단계](02-configure.md)에서 EKS 관리자로 넣습니다).

기본 셸이 zsh 이므로 리전을 `~/.zshrc` 에 등록합니다:

```bash
echo 'export AWS_REGION=ap-northeast-2 AWS_DEFAULT_REGION=ap-northeast-2' >> ~/.zshrc
source ~/.zshrc
```

배포 스크립트는 `bash scripts/...` 처럼 bash 로 실행합니다(macOS 에 기본 포함).

## 1-4. 리포 받기

```bash
mkdir -p ~/work && cd ~/work
git clone https://github.com/kimjoonhyung/awsome-ai-gateway.git
cd awsome-ai-gateway
```

> 이 리포는 **비공개**입니다. 처음 clone 할 때 GitHub 로그인을 요구합니다.
> - Windows(Git for Windows): 브라우저 로그인 창이 뜹니다(Git Credential Manager). 접근 권한이 있는 GitHub 계정으로 로그인하세요.
> - macOS / Linux: 사용자 이름에 GitHub 아이디, 비밀번호에 **Personal access token** 을 넣습니다
>   (GitHub → Settings → Developer settings → Personal access tokens → Fine-grained, 이 리포 **Contents: Read-only**).
> - 리포를 고객사 GitHub 등으로 복사해 쓴다면 그 주소로 바꾸세요.

## 1-5. Bedrock 모델 · 할당량 확인

Windows 문서의 [Bedrock 모델 확인](01-prerequisites-windows.md#bedrock-모델-확인)과
[할당량 확인](01-prerequisites-windows.md#할당량-확인) 명령을 그대로 실행하면 됩니다(명령이 동일합니다).

다음: [2. 설정 파일 작성](02-configure.md)

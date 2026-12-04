# 1. 도구 설치 — Linux (Ubuntu / Debian 기준)

> 배포 스크립트와 Terraform·Helm 명령은 OS 와 무관하게 같습니다. 이 문서는 **도구 설치 방법만** Linux 에 맞춘 것입니다.
> (이 리포의 배포 검증은 Windows 에서 했습니다. 다른 배포판은 각 도구의 공식 설치 문서를 따르세요.)
> 아키텍처는 x86_64 기준입니다. ARM(aarch64) 이면 URL 의 `amd64`/`x86_64` 를 `arm64`/`aarch64` 로 바꾸세요.

## 1-1. 도구 설치

```bash
sudo apt-get update
sudo apt-get install -y curl unzip jq git python3 python3-pip openssl gnupg lsb-release

# AWS CLI v2
curl -sSL "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o /tmp/awscliv2.zip
unzip -q /tmp/awscliv2.zip -d /tmp && sudo /tmp/aws/install

# Terraform (HashiCorp apt 저장소)
curl -fsSL https://apt.releases.hashicorp.com/gpg | sudo gpg --dearmor -o /usr/share/keyrings/hashicorp.gpg
echo "deb [signed-by=/usr/share/keyrings/hashicorp.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" \
  | sudo tee /etc/apt/sources.list.d/hashicorp.list
sudo apt-get update && sudo apt-get install -y terraform

# kubectl
curl -sSLo /tmp/kubectl "https://dl.k8s.io/release/$(curl -sL https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
sudo install -m 0755 /tmp/kubectl /usr/local/bin/kubectl

# Helm
curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash

# uv
curl -LsSf https://astral.sh/uv/install.sh | sh
```

새 터미널을 열거나 `source ~/.bashrc` 를 실행하세요.

## 1-2. 설치 확인

```bash
aws --version; terraform version; helm version --short; kubectl version --client
jq --version; python3 --version; uv --version; openssl version
```

> Linux 에서는 이 가이드의 `py` 명령을 모두 **`python3`** 로 바꿔 실행하세요.

## 1-3. AWS 자격증명

```bash
aws configure          # 또는 aws configure sso && aws sso login
aws sts get-caller-identity
echo 'export AWS_REGION=ap-northeast-2 AWS_DEFAULT_REGION=ap-northeast-2' >> ~/.bashrc && source ~/.bashrc
```

`Arn` 을 메모해 두세요([2단계](02-configure.md)에서 EKS 관리자로 넣습니다).

> EC2 에서 작업한다면 인스턴스 역할(IAM Role)을 써도 됩니다. 이때 `aws sts get-caller-identity` 의 Arn 은
> `assumed-role/...` 형식으로 나오므로, 2단계에는 **역할 ARN**(`arn:aws:iam::<계정>:role/<역할 이름>`)을 넣으세요.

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
[할당량 확인](01-prerequisites-windows.md#할당량-확인) 명령을 그대로 실행하면 됩니다.

다음: [2. 설정 파일 작성](02-configure.md)

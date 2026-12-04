# 3. 인프라 + 서비스 배포

모든 명령은 **리포 루트**(`awsome-ai-gateway/`)에서 실행합니다.
Windows 는 **Git Bash**, macOS/Linux 는 터미널을 쓰세요.

> 📝 **Windows / macOS / Linux 차이는 Python 실행 명령 하나뿐입니다.**
> 아래에서 `py` 로 적힌 곳을 macOS·Linux·**작업 서버**에서는 `python3` 로 바꿔 실행하세요.
>
> 🖥️ **작업 서버(점프 호스트)에서 한다면** 3-3 의 `terraform apply` 와 3-6 의 `install-eks.sh` 는
> 세션이 끊겨도 계속 돌도록 **tmux 안에서** 실행하세요([1-4](01-prerequisites-jumphost.md#1-4-긴-작업은-반드시-tmux-안에서)).

전체 소요: 처음 배포 기준 약 60~90분 (대부분 AWS 가 리소스를 만드는 대기 시간)

| 단계 | 명령 | 시간 |
|---|---|---|
| 3-1 | Terraform 상태 저장소 | 1분 |
| 3-2 | BI 챗 Lambda 패키지 | 1분 |
| 3-3 | `terraform apply` | 25~35분 |
| 3-4 | 이미지 빌드 | 5~10분 |
| 3-5 | 웹서치 Gateway, BI 챗 Runtime | 2~3분 |
| 3-6 | `install-eks.sh` (서비스 + DNS) | 15~20분 |
| 3-7 | 확인 | 2분 |

---

## 3-1. Terraform 상태 저장소 만들기 (계정당 1회)

Terraform 이 "무엇을 만들었는지" 기록하는 S3 버킷과 잠금용 DynamoDB 테이블을 만듭니다.

```bash
bash deployment/scripts/bootstrap-tfstate.sh
```

끝에 출력되는 버킷 이름을 확인하세요. 기본값은 `llm-gateway-vanilla-tfstate-<계정ID>` 와 `llm-gateway-vanilla-tflock` 입니다.

## 3-2. BI 챗 Lambda 패키지 만들기

BI 챗이 DB 를 조회할 때 쓰는 Lambda 2개의 코드를 묶습니다. **Terraform 보다 먼저** 해야 합니다
(안 하면 `terraform plan` 이 `could not archive missing directory` 로 실패합니다).

```bash
py admin-chat-agent/lambdas/build_lambdas.py        # macOS/Linux: python3 ...
```

`✅ Lambda 패키지 준비 완료` 가 나오면 됩니다. 어느 OS 에서 실행해도 Lambda(Linux)용 패키지를 받습니다.

## 3-3. 인프라 만들기 (Terraform)

```bash
cd deployment/terraform/environments/llm-gateway-prod

ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
terraform init \
  -backend-config="bucket=llm-gateway-vanilla-tfstate-${ACCOUNT_ID}" \
  -backend-config="dynamodb_table=llm-gateway-vanilla-tflock"
```

> `"dynamodb_table" is deprecated` 경고는 무시해도 됩니다. `Terraform has been successfully initialized!` 가 나오면 성공입니다.

만들어질 내용을 먼저 확인합니다:

```bash
terraform plan -out tf.plan
```

마지막 줄이 `Plan: 2xx to add, 0 to change, 0 to destroy.` 형태인지 확인하세요.
**처음 배포인데 `to change` 나 `to destroy` 가 0 이 아니면 멈추고** 설정을 다시 보세요(다른 상태 파일을 가리키고 있을 수 있습니다).

적용합니다. **이 순간부터 비용이 발생합니다.**

```bash
terraform apply tf.plan
```

25~35분 걸립니다. EKS 클러스터(약 10분), Aurora(약 6분), ElastiCache, RDS Proxy 가 가장 오래 걸립니다.
`Apply complete!` 가 나오면 성공입니다.

> 실패하면 오류 메시지를 확인하고 고친 뒤 `terraform plan -out tf.plan && terraform apply tf.plan` 을 다시 실행하세요.
> 이미 만들어진 것은 그대로 두고 남은 것만 만듭니다. 자주 나오는 오류는 [문제 해결](troubleshooting.md#terraform) 참고.

리포 루트로 돌아갑니다:

```bash
cd ../../../..
```

## 3-4. 컨테이너 이미지 빌드 (AWS CodeBuild)

서비스 7종의 이미지를 AWS CodeBuild 에서 빌드해 ECR 에 올립니다. **로컬에 Docker 가 없어도 됩니다.**

```bash
py deployment/scripts/build_images.py               # macOS/Linux: python3 ...
```

소스를 zip 으로 묶어 S3 에 올리고, 빌드 2개(amd64 서비스 6종, arm64 BI 챗 에이전트)를 동시에 돌립니다.

```
3) 빌드 진행 상황 (보통 5~10분)
  [13:42:44] amd64  IN_PROGRESS / PROVISIONING
  ...
  [13:46:01] amd64  SUCCEEDED / COMPLETED
✅ 완료. 이미지 태그 20261202-1342 를 deployment/.image-tag 에 기록했습니다.
```

태그는 `deployment/.image-tag` 에 저장되고, 다음 단계 스크립트들이 자동으로 읽습니다.

## 3-5. 웹서치 Gateway · BI 챗 Runtime 만들기

이 두 가지는 Terraform 이 아니라 스크립트로 만듭니다.

**웹서치** (Bedrock AgentCore Gateway — 관리형 웹서치는 us-east-1 에만 있어 그곳에 만듭니다):

```bash
uv run --no-project --with boto3 python deployment/scripts/provision_agentcore_websearch.py deploy
```

```
[provision] gateway READY
[provision] target READY
AGENTCORE_GATEWAY_URL=https://llm-gateway-prod-websearch-xxxx.gateway.bedrock-agentcore.us-east-1.amazonaws.com/mcp
```

**BI 챗 에이전트** (Bedrock AgentCore Runtime, 3-4 에서 빌드한 arm64 이미지 사용):

```bash
py deployment/scripts/deploy_chat_agent.py          # macOS/Linux: python3 ...
```

```
2) Code Interpreter
   Code Interpreter: READY
3) AgentCore Runtime
   Runtime: READY
✅ 완료
   AGENTCORE_RUNTIME_ARN=arn:aws:bedrock-agentcore:...:runtime/llm_gateway_prod_admin_chat_agent-xxxx
```

두 리소스는 이름으로 찾기 때문에 URL/ARN 을 어디에 복사할 필요가 없습니다. 다음 단계가 알아서 연결합니다.

> 기능을 쓰지 않을 거라면 이 단계를 건너뛰어도 됩니다. 다음 단계에서 "없음" 으로 표시되고 해당 기능만 꺼집니다.

## 3-6. 서비스 배포 + DNS (install-eks.sh)

```bash
bash deployment/scripts/install-eks.sh prod
```

이 스크립트가 하는 일:

1. Terraform 출력값(DB·Redis 주소, IAM 역할, Cognito, 도메인, 인증서)과 이미지 태그 읽기
2. `kubectl` 연결 설정 (`aws eks update-kubeconfig`)
3. 관측 스택 설치 — Prometheus, Grafana, OTel Collector (`observability` 네임스페이스)
4. ACM 인증서 발급 대기, 웹서치·BI 챗 리소스 찾기
5. **Helm 으로 서비스 6종 설치** — 먼저 DB 마이그레이션 Job 이 돌고, 그다음 서비스가 뜹니다
6. ALB 주소를 확인해 **Route 53 에 A 레코드 3개** 생성 (외부 DNS 면 추가할 CNAME 을 출력)
7. BI 챗용 읽기 전용 DB 계정 비밀번호 설정

정상이면 끝부분이 이렇게 나옵니다:

```
✓  Helm install 완료
✓  NEXTAUTH_URL = https://llm-admin.example.com (도메인 사용) — 패치 스킵
✓  ALB: k8s-llmgatewayprod-xxxx.ap-northeast-2.elb.amazonaws.com
✓  Route 53 A(alias) 레코드: llm.example.com, llm-admin.example.com, llm-api.example.com → ALB
✓  gateway_chat_reader 비밀번호 설정 + Secrets Manager 저장 완료
```

> `Grafana IRSA 미설정` 경고는 무시해도 됩니다(Grafana 에서 CloudWatch 를 직접 보지 않을 뿐, 나머지 지표는 정상).

> 이 스크립트는 **여러 번 실행해도 안전**합니다. 설정을 바꾸거나 새 이미지를 올린 뒤에도 같은 명령으로 반영합니다.

## 3-7. 확인

```bash
kubectl get pods -n llm-gateway
```

14개 파드가 모두 `Running` / `1/1` 이어야 합니다 (gateway-proxy 3, admin-api 3, admin-ui 2, cost-recorder-worker 3, notification-worker 2, scheduler 1).

```bash
curl -s https://llm.example.com/health
curl -s https://llm-api.example.com/health
curl -s https://llm-admin.example.com/api/health
```

```
{"status":"healthy","components":{"postgresql":{"status":"up"},"redis":{"status":"up"}},"degradation_level":"HEALTHY"}
{"status":"alive"}
{"status":"ok","service":"admin-ui"}
```

> 방금 만든 DNS 레코드가 내 PC 에 반영되기까지 몇 분 걸릴 수 있습니다. `Could not resolve host` 가 나오면 잠시 후 다시 시도하세요.

배포 완료! 다음: [4. 첫 관리자 로그인 · 팀 예산 설정](04-first-admin.md)

# 문제 해결

실제 배포 중에 만난 문제와 해결 방법입니다. 대부분은 이 리포의 스크립트에 이미 반영돼 있어
그대로 따라 하면 만나지 않지만, 직접 명령을 칠 때나 설정을 바꿀 때 참고하세요.

## Windows / Git Bash

| 증상 | 원인 | 해결 |
|---|---|---|
| `python` 을 치면 Microsoft Store 가 열리거나 아무 일도 없음 | Windows 기본 `python` 은 스토어 바로가기 | `py` 를 쓰세요 |
| `aws ... /aws/bedrock/...` 에 `C:/Program Files/Git/aws/...` 가 들어감 | Git Bash 가 `/` 로 시작하는 인자를 Windows 경로로 바꿈 | 명령 앞에 `MSYS_NO_PATHCONV=1` (스크립트는 이미 설정) |
| `MSYS_NO_PATHCONV=1` 상태에서 `jq ... /d/work/file.json` → 파일 없음 | Windows 프로그램은 `/d/...` 경로를 모름 | `D:/work/file.json` 형식으로 |
| `helm ...` → `Error: repo  not found` | helm.exe 가 `/d/...` 경로를 차트 저장소 이름으로 착각 | `install-eks.sh` 는 `cygpath -m` 으로 변환함. 직접 칠 때는 상대 경로나 `D:/...` 사용 |
| 설치한 도구가 `command not found` | 새 PATH 는 새 터미널에서만 보임 | 터미널을 모두 닫고 다시 열기 |
| PowerShell 스크립트 한글이 깨지거나 문법 오류 | Windows PowerShell 5.1 은 BOM 없는 UTF-8 을 ANSI 로 읽음 | 꾸러미의 `.ps1` 은 BOM 포함으로 만들어짐. 직접 고쳤다면 "UTF-8 with BOM" 으로 저장 |

## Terraform

| 증상 | 원인 | 해결 |
|---|---|---|
| `could not archive missing directory: .../agentcore-runtime/build/query_db` | BI 챗 Lambda 패키지를 안 만듦 | `py admin-chat-agent/lambdas/build_lambdas.py` 후 다시 plan |
| `ResourceAlreadyExistsException: ... /aws/bedrock/modelinvocations` | 계정에 같은 이름의 로그 그룹이 이미 있음(다른 사용자·콘솔) | 이 리포는 전용 이름 `/aws/bedrock/modelinvocations/llm-gateway-prod` 을 씀. 원본 모듈을 썼다면 `log_group_name` 을 바꾸세요 |
| `"dynamodb_table" is deprecated` 경고 | Terraform 1.10+ 의 S3 자체 잠금 권장 | 무시해도 됨 |
| apply 중간에 실패 | 일시 오류·할당량 | 원인 해결 후 `terraform plan -out tf.plan && terraform apply tf.plan` 재실행 (만든 것은 유지) |
| `VpcLimitExceeded` / `AddressLimitExceeded` | VPC·탄력적 IP 할당량 부족 | [할당량 확인](01-prerequisites-windows.md#할당량-확인), Service Quotas 에서 증설 요청 |
| plan 에 예상 못한 `to destroy` | 다른 상태 파일/계정을 가리킴 | `aws sts get-caller-identity` 와 `terraform init` 의 버킷 이름 확인 |

## 배포 스크립트 (install-eks.sh)

| 증상 | 원인 | 해결 |
|---|---|---|
| `Terraform output 누락: REDIS_HOST` | (원본 버그) Valkey 클러스터 모드는 primary endpoint 가 비어 있음 | 이 리포는 configuration endpoint 를 출력하도록 수정됨 |
| `이미지 태그가 없습니다` | 이미지 빌드 전 | `py deployment/scripts/build_images.py` |
| `kubectl` 이 `Unauthorized` / `You must be logged in` | `eks_access_entries` 의 ARN 이 지금 자격증명과 다름 | [2단계 ② EKS 관리자](02-configure.md#2-2-꼭-바꿀-것-4가지) 확인 후 `terraform apply` |
| 파드가 오래 `Pending` | Fargate 는 파드마다 노드를 새로 띄움(1~2분) | 3분 이상이면 `kubectl describe pod <이름> -n llm-gateway` 의 Events 확인 |
| 인증서 대기에서 20분 초과 | ACM DNS 검증 레코드가 없음 | 외부 DNS 면 `terraform output acm_validation_records` 의 CNAME 추가 |
| 관리 콘솔 로그인 후 이상한 주소(http://k8s-...elb...)로 이동 | (원본 버그) 도메인이 있어도 관리 콘솔 주소를 ALB 주소로 덮어씀 | 이 리포는 수정됨. 이미 그렇게 됐다면 `install-eks.sh` 재실행 |

## 로그인 · 사용

| 증상 | 원인 | 해결 |
|---|---|---|
| 관리 콘솔: *This account is not registered in the gateway* | 게이트웨이에 사용자가 아직 없음(등록은 키 발급 때 일어남) | 그 계정으로 [키를 한 번 발급](04-first-admin.md#4-3-관리자-pc-에서-처음-키-발급--게이트웨이에-등록) 후 다시 로그인 |
| 모델 호출 `429 Budget limit exceeded` (처음부터) | 팀 예산이 없음 | [팀 예산 설정](04-first-admin.md#4-5-팀-예산-설정-필수) |
| `404 Model '...' is inactive` | 꺼진 모델 요청 (예: Haiku) | Opus/Sonnet 사용, 또는 관리 콘솔에서 모델 켜기. Claude Code 는 Haiku 슬롯을 Sonnet 으로 매핑해야 함 |
| `POST /v1/auth/exchange` → `422 request: Field required` | 요청 본문 없음 | 본문 `{"device_name":"cli"}` 필요 (gateway-cli 는 자동) |
| 관리 API 직접 호출 시 `401 Invalid or expired token` | 관리 API 는 **관리 콘솔용** Cognito 앱 클라이언트 토큰만 받음 | 관리 작업은 관리 콘솔에서. 자동화가 필요하면 서비스 토큰(`/admin/service-tokens` API 로 발급, `Bearer svc-...`) 사용 |
| BI 챗 첫 질문에 `RetryableConflictException` | 세션을 열 때 보내는 준비 요청과 겹침 | 몇 초 뒤 다시 질문 |
| 로그인 시 *Run: gateway-cli login* | 로그인 갱신 토큰 만료(약 7일) | `gateway-cli login ...` 재실행 또는 연결 스크립트 재실행 |

## 사용자 PC

| 증상 | 원인 | 해결 |
|---|---|---|
| Windows 연결 스크립트: *관리자 권한 PowerShell 에서 실행하세요* | Claude Code 공용 설정 폴더에 쓰기 위해 필요 | PowerShell 우클릭 → 관리자 권한으로 실행 |
| `uv` / `claude` 가 없다고 나옴 | 준비물 미설치, 또는 설치 후 창을 다시 안 엶 | [5단계 준비물](05-connect-claude-code.md) 설치 후 새 창 |
| Claude Code 가 `Not logged in · Please run /login` | 키 발급 도구가 OIDC 설정을 못 받음 | 연결 스크립트를 다시 실행(`gateway-cli setup` 이 OIDC 설정을 함께 씀) |
| 회사 프록시 환경에서 TLS 오류 | 사내 루트 인증서 | `NODE_EXTRA_CA_CERTS=<사내 CA.pem>` 환경변수 설정 |

## 그래도 안 되면

```bash
kubectl get pods -n llm-gateway
kubectl logs -n llm-gateway deploy/llm-gateway-gateway-proxy --tail=100
kubectl logs -n llm-gateway deploy/llm-gateway-admin-api --tail=100
kubectl get events -n llm-gateway --sort-by=.lastTimestamp | tail -20
```

원본 프로젝트의 상세 문제 해결 문서: `docs/legacy/deployment-docs/eks-fargate/troubleshooting.md` (일부는 현재 구성과 다름).

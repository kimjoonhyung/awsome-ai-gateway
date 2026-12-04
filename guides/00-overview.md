# 0. 전체 그림과 비용

이 문서를 먼저 읽고 "무엇이 만들어지고, 얼마가 들고, 무엇을 준비해야 하는지" 확인하세요.

## 무엇이 만들어지나

배포가 끝나면 AWS 계정에 아래가 생깁니다. 전부 Terraform·스크립트가 만들고, [8. 삭제](08-teardown.md)로 지울 수 있습니다.

| 구분 | 리소스 | 역할 |
|---|---|---|
| 네트워크 | VPC 1개, 서브넷(2개 AZ), NAT Gateway 2개 | 게이트웨이 전용 네트워크 |
| 실행 환경 | EKS 클러스터(Fargate) | 서비스 6종이 컨테이너로 실행 |
| 데이터 | Aurora PostgreSQL(인스턴스 2대) + RDS Proxy | 사용자·키·예산·사용량 |
| 캐시 | ElastiCache Valkey(클러스터 모드 3샤드 × 3노드) | 키 검증·예산·사용량 제한 실시간 처리 |
| 로그인 | Cognito User Pool | 회사 계정 SSO (사용자/그룹 관리) |
| 입구 | ALB 1개 + ACM 인증서 + Route 53 레코드 3개 | `llm.` / `llm-admin.` / `llm-api.` 도메인 |
| 빌드 | ECR 리포지토리 7개 + CodeBuild 2개 | 컨테이너 이미지 (로컬 Docker 불필요) |
| 선택 기능 | Bedrock 호출 로깅, AgentCore(웹서치·BI 챗), Lambda 2개 | 감사·웹서치·자연어 BI |

서비스 6종: `gateway-proxy`(모델 호출 프록시), `admin-api`(관리 API·키 발급), `admin-ui`(관리 콘솔),
`cost-recorder-worker`(사용량 기록), `notification-worker`(알림), `scheduler`(주기 작업).

## 비용 (추정)

**기본 설정(HA, 원본 prod 규모) 기준 월 약 $2,500** 입니다. 서울 리전 on-demand 단가로 어림한 값이며
실제 금액은 사용량·환율·할인에 따라 다릅니다. 켜 두는 것만으로 나가는 비용이니, 테스트가 끝나면 꼭 삭제하세요.

| 리소스 | 기본값 | 월 추정 |
|---|---|---|
| ElastiCache Valkey | `cache.r7g.large` × 9 | ~$1,500 |
| Aurora PostgreSQL | `db.r7g.large` × 2 + RDS Proxy | ~$500~600 |
| EKS + Fargate 파드 | 컨트롤 플레인 + 파드 약 20개 | ~$300~500 |
| NAT Gateway | 2개 + 트래픽 | ~$70+ |
| ALB, Secrets Manager, CloudWatch 등 | | ~$50~100 |

여기에 **Bedrock 모델 사용료**(토큰 단위)와 웹서치(약 $7 / 1,000회)가 사용량만큼 더해집니다.

> 💡 비용을 줄이려면 [7. 운영 — 규모 조정](07-operations.md#규모-조정)을 보세요.
> 예: Valkey `cache.t4g.medium` + 샤드당 replica 1, Aurora `db.t4g.medium` 으로 낮추면 HA 구조를 유지한 채 월 $700~900 수준까지 줄일 수 있습니다(추정).

## 준비물 체크리스트

- [ ] **AWS 계정**과 관리자 수준 권한의 IAM 사용자/역할 (VPC·EKS·IAM·RDS 등을 만듭니다)
- [ ] **도메인** — Route 53 퍼블릭 호스팅 영역이 있으면 DNS 가 전부 자동입니다.
      외부 DNS(가비아, Cloudflare 등)도 가능하지만 CNAME 몇 개를 직접 추가해야 합니다.
      **아직 없다면** → [2-A. 도메인이 아직 없을 때](02-domain-options.md) (회사 DNS 팀에 하위 도메인 위임 요청을 권장 — 처리에 며칠 걸릴 수 있으니 먼저 요청해 두세요)
- [ ] **Bedrock 모델 사용 가능 여부** — [1단계 문서](01-prerequisites-windows.md#bedrock-모델-확인)에서 명령으로 확인합니다.
- [ ] **서비스 할당량(Quota)** — 새로 VPC 1개, 탄력적 IP 2개가 필요합니다. 계정에 이미 리소스가 많다면 확인하세요.
- [ ] 관리자로 쓸 **이메일 주소** (Cognito 임시 비밀번호가 이 주소로 갑니다)

## 어디에서 배포하나

| 내 환경 | 권장 |
|---|---|
| 회사 **VDI**, 관리자 권한이 없거나 프로그램 설치·외부 다운로드가 막힌 사내 PC | **[작업 서버(점프 호스트)](01-prerequisites-jumphost.md)** — AWS 안에 배포용 EC2 를 만들고 브라우저로 접속. VDI 에는 설치할 것이 없음 |
| 관리자 권한이 있고 인터넷이 자유로운 PC | 내 PC 에 도구 설치 — [Windows](01-prerequisites-windows.md) · [macOS](01-prerequisites-macos.md) · [Linux](01-prerequisites-linux.md) |

어느 쪽이든 이후 단계(2~8)는 같습니다.

## 전체 흐름

```
1. 배포 환경 준비 (작업 서버 또는 내 PC 에 terraform, helm, kubectl, jq, AWS CLI, Python)
2. terraform.tfvars 작성 — 도메인, 관리자 이메일, 모델
3. 배포
   3-1. Terraform 상태 저장소 만들기          (1분)
   3-2. BI 챗 Lambda 패키지 만들기            (1분)
   3-3. terraform apply — 인프라              (25~35분)
   3-4. 이미지 빌드 (CodeBuild)               (5~10분)
   3-5. 웹서치 Gateway / BI 챗 Runtime 만들기 (2~3분)
   3-6. install-eks.sh — 서비스 배포 + DNS     (15~20분)
4. 관리자 로그인, 팀 예산 설정
5. 사용자 PC 연결
```

## 이 리포가 원본과 다른 점

원본 프로젝트(`docs/legacy/`)는 여러 AWS 계정을 오가는 구성과 이미 운영 중인 환경을 전제로 쓰여 있었습니다.
이 리포는 **빈 계정 하나에 처음부터 배포**하는 경로를 기준으로 정리했고, 그 과정에서 아래를 바꿨습니다.

- 모든 클라이언트(Claude Code, Cowork)를 **한 계정**의 Bedrock 으로 보냄 (Codex 는 비활성)
- 기본 모델: 서울 **in-region** Opus 5 / Sonnet 5, 대체: Sonnet 5.5(global). **쿼터 초과(429)에도 대체 모델로 전환**
- 이미지를 **CodeBuild**에서 빌드 (로컬 Docker 불필요)
- 도메인·인증서·DNS·시크릿·BI 챗 권한을 Terraform/스크립트로 자동화 (원본은 수동)
- Windows(Git Bash)에서 그대로 동작하도록 스크립트 수정
- 원본 스크립트 버그 수정 (Redis 엔드포인트, 관리 콘솔 주소, 로그 그룹 충돌 등 — [문제 해결](troubleshooting.md) 참고)

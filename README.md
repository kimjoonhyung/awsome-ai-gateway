# AWSome AI Gateway

> ⚠️ 데모/프로토타입입니다. 운영에 쓰기 전에 보안·비용·운영 절차를 검토하세요.

사내에서 **Claude Code**와 **Cowork(Claude Desktop)**를 쓰는 사람들을 위한 LLM 게이트웨이입니다.
회사 계정(Cognito SSO)으로 로그인하면 개인 키(Virtual Key)가 자동으로 발급되고, 모든 요청은
게이트웨이를 거쳐 **내 AWS 계정의 Amazon Bedrock**으로 갑니다.

| 기능 | 설명 |
|---|---|
| SSO 로그인 → 키 자동 발급 | 사용자는 API 키를 직접 다루지 않습니다. 키는 1시간마다 자동 갱신됩니다. |
| 모델 라우팅 | 기본은 서울 리전 in-region 모델(Claude Opus 5 / Sonnet 5), 장애·쿼터 초과 시 대체 모델(Sonnet 5.5, global)로 자동 전환 |
| 예산 / 사용량 제한 | 팀·사용자·앱별 월 예산, 분당 요청/토큰 제한, 사용량·비용 대시보드 |
| 서버사이드 웹서치 | 모델이 필요할 때 게이트웨이가 웹을 검색해 답에 반영 (클라이언트 설정 불필요) |
| 호출 로깅 | 모든 Bedrock 호출의 요청/응답을 CloudWatch Logs(큰 본문은 S3)에 저장, 관리 콘솔에서 감사 |
| BI 챗 어시스턴트 | 관리 콘솔에서 "이번 달 팀별 비용은?"처럼 자연어로 물으면 SQL 조회 + 차트로 답 |

## 구성

```
 사용자 PC                                AWS (예: ap-northeast-2)
 ─────────                                ───────────────────────────────────────────────
 Claude Code ─┐                           ALB (HTTPS, ACM 인증서)
 Cowork       ├─ https://llm.<도메인> ───▶  ├─ gateway-proxy ──▶ Amazon Bedrock (Claude)
              │                           │     │  예산·제한·라우팅·웹서치        └─ 호출 로그 → CloudWatch / S3
 gateway-cli ─┴─ https://llm-api.<도메인> ▶  ├─ admin-api ─────▶ Cognito (SSO), AgentCore (BI 챗)
 브라우저 ──────  https://llm-admin.<도메인> ▶  └─ admin-ui (관리 콘솔)
                                           EKS Fargate · Aurora PostgreSQL · ElastiCache(Valkey)
```

## 시작하기

처음이라면 아래 순서대로 따라 하세요. 각 단계는 실제 배포로 검증한 명령만 담았습니다.

| 단계 | 문서 | 소요 |
|---|---|---|
| 0 | [전체 그림과 비용](guides/00-overview.md) | 10분 |
| 1 | 배포 환경 준비 — **[작업 서버(VDI·사내 PC 권장)](guides/01-prerequisites-jumphost.md)** 또는 내 PC: [Windows](guides/01-prerequisites-windows.md) · [macOS](guides/01-prerequisites-macos.md) · [Linux](guides/01-prerequisites-linux.md) | 15~20분 |
| 2 | [설정 파일 작성 (도메인·관리자·모델)](guides/02-configure.md) · 도메인이 없다면 [2-A](guides/02-domain-options.md) | 10분 |
| 3 | [인프라 + 서비스 배포](guides/03-deploy.md) | 60~90분 |
| 4 | [첫 관리자 로그인 · 팀 예산 설정](guides/04-first-admin.md) | 10분 |
| 5 | [사용자 PC 연결 — Claude Code · Cowork (한 줄 설치)](guides/05-connect-claude-code.md) | 사용자당 5분 |
| 6 | [Cowork 설치 파일 (선택: 오프라인·대량 배포)](guides/06-connect-cowork.md) | — |
| 7 | [운영 (모델·예산·업데이트)](guides/07-operations.md) | — |
| 8 | [삭제 (비용 중단)](guides/08-teardown.md) | 30분 |
| — | [문제 해결](guides/troubleshooting.md) | — |

> 📖 **가이드를 웹 페이지로 보기** — 리포 루트에서
> `uv run --no-project --with markdown --with pygments python scripts/build_docs_html.py` 를 실행하고
> 생성된 `docs-html/index.html` 을 브라우저로 여세요(인터넷 연결 없이 열림, git 에는 올라가지 않음).

## 폴더 구조

```
guides/                                       ← 따라 하는 순서 (여기서 시작)
deployment/                                   ← 배포에 필요한 것 전부 (deployment/README.md)
  jumphost/jumphost.yaml                      ← 배포 작업 서버(EC2, Session Manager 접속) CloudFormation
  terraform/environments/llm-gateway-prod/    ← 인프라. terraform.tfvars 하나만 고치면 됨
  charts/llm-gateway/                         ← Helm 차트 (EKS 에 올라가는 서비스)
  scripts/                                    ← 배포 스크립트 (가이드에서 순서대로 사용)
  codebuild/buildspec.yml                     ← 이미지 빌드 (AWS CodeBuild, 로컬 Docker 불필요)
gateway-proxy/                                ← 모델 호출 프록시 (예산·제한·라우팅·폴백·웹서치)
admin-api/                                    ← 관리 API, 로그인·키 발급, 사용자 PC 한 줄 설치 스크립트
admin-ui/                                     ← 관리 콘솔 (Next.js)
cost-recorder-worker/  notification-worker/   ← 사용량 기록, 알림
admin-chat-agent/                             ← BI 챗 에이전트 (Bedrock AgentCore Runtime)
db/                                           ← DB 스키마 / 마이그레이션 (0046 = 이 리포의 모델·라우팅 기본값)
gateway-cli/                                  ← 사용자 PC 용 로그인·키 발급 도구
cowork-installer/                             ← Cowork(Windows) 설치 파일 빌드 (선택, guides/06)
scripts/onboard-*.{ps1,sh}                    ← 오프라인 꾸러미용 연결 스크립트 (guides/05 부록)
scripts/build_docs_html.py                    ← 가이드를 HTML 로 만들기 → docs-html/ (git 제외)
docker-compose.yml, config/, mock/            ← 로컬 개발용 (이 리포에서 검증하지 않음)
legacy/                                       ← 원본 도구 중 가이드에서 쓰지 않는 것 (참고용)
docs/legacy/                                  ← 원본 프로젝트 문서 (참고용, 현재 구성과 다른 부분 있음)
```

## 만든 사람

### 이 리포 — 단일 계정 배포 · 한 줄 설치 · 가이드 재정리

| Name | Role | Contact |
|------|------|---------|
| **김준형** | Solutions Architect | [Email](mailto:joonkim@amazon.com) |

### 원본 프로젝트 — AWSome AI Gateway

원본 문서: [`docs/legacy/README.original.md`](docs/legacy/README.original.md)

**Original Builders**

| Name | Role | Contact |
|------|------|---------|
| **Kyutae Park, Ph.D.** | AWS AI Specialist Solutions Architect | [Email](mailto:kyutae@amazon.com) |
| **Minjae An** | AWS Forward Deployed DL Architect | [Email](mailto:aminjae@amazon.com) |

**Contributors**

| Name | Role | Contact |
|------|------|---------|
| **Charlie Chang** | AWS Sr. Generative AI Strategist | [Email](mailto:subchang@amazon.com) |
| **Debasish Mishra** | AWS Sr. Data Scientist | [Email](mailto:misdebas@amazon.com) |
| **Gonsoo Moon** | AWS Sr. AI Specialist Solutions Architect | [Email](mailto:moongons@amazon.com) |
| **Sue Cha** | AWS Deep Learning Architect | [Email](mailto:suecha@amazon.com) |
| **Yash Shah** | AWS Data Science Manager | [Email](mailto:syash@amazon.com) |
| **Youngjoon Choi** | AWS Sr. AI Specialist Solutions Architect Manager | [Email](mailto:choijoon@amazon.com) |

## 라이선스

[LICENSE](LICENSE)

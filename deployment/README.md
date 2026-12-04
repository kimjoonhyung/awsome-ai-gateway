# deployment/

AWS(EKS Fargate)에 게이트웨이를 배포하는 데 필요한 모든 것입니다. **따라 하는 순서는 [guides/](../guides/) 를 보세요.**
이 문서는 폴더 안내만 합니다.

```
deployment/
├── terraform/
│   ├── environments/llm-gateway-prod/   ← 배포에 쓰는 환경. terraform.tfvars 하나만 고친다 (guides/02)
│   │     main.tf · variables.tf · outputs.tf      원본 모듈 연결
│   │     domain.tf                                 도메인 · ACM 인증서 · Route 53 검증
│   │     build.tf                                  ECR · CodeBuild (이미지 빌드)
│   │     secrets.tf                                Helm 이 읽는 시크릿(app/redis) 자동 생성
│   │     chat_agent.tf                             BI 챗용 admin-api 권한
│   ├── environments/llm-gateway-dev/    ← 원본의 dev 환경 (이 리포에서 검증하지 않음)
│   └── modules/                         ← vpc · eks-fargate · aurora · elasticache · cognito · irsa ·
│                                           alb-controller · external-secrets · agentcore-runtime ·
│                                           bedrock-invocation-logging · body-logging
├── charts/llm-gateway/                  ← Helm 차트. 규모·환경변수는 values-eks-fargate-prod.yaml
├── codebuild/buildspec.yml              ← CodeBuild 이미지 빌드 명령
├── jumphost/jumphost.yaml               ← 배포 작업 서버(EC2 + Session Manager) CloudFormation (guides/01-prerequisites-jumphost)
├── observability/                       ← Prometheus · Grafana · OTel Collector (install-eks.sh 가 설치)
└── scripts/
      bootstrap-tfstate.sh        Terraform 상태 저장소 (계정당 1회)          guides/03-1
      build_images.py             이미지 빌드 → ECR (CodeBuild)               guides/03-4
      provision_agentcore_websearch.py   웹서치 Gateway (us-east-1)          guides/03-5
      deploy_chat_agent.py        BI 챗 AgentCore Runtime                     guides/03-5
      install-eks.sh              Helm 배포 + DNS + BI 챗 DB 계정              guides/03-6
      make_client_bundle.py       오프라인 사용자 꾸러미 / Cowork 빌드 설정      guides/05 부록, 06
      db-shell.sh                 DB 에 SQL 실행 (클러스터 안 임시 파드)         guides/07
      teardown.sh                 전체 삭제                                    guides/08
```

로컬에서 서비스만 띄워 보는 개발용 구성은 리포 루트의 `docker-compose.yml` 입니다(이 리포에서 검증하지 않음).
원본 프로젝트의 배포 문서·도구는 `docs/legacy/deployment-docs/` 와 `legacy/` 에 있습니다.

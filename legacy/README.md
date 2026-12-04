# legacy/

원본 프로젝트에 있던 도구 중 **이 리포의 가이드에서 쓰지 않는 것**을 참고용으로 모아 둔 곳입니다.
지우지 않은 이유는 다른 구성(여러 AWS 계정, 사내 배포 패키지 등)이 필요한 고객이 참고할 수 있게 하기 위해서입니다.
여기 있는 것은 이 리포에서 검증하지 않았고, 일부는 현재 구성과 맞지 않습니다.

| 폴더 / 파일 | 원래 용도 | 이 리포에서 대신 쓰는 것 |
|---|---|---|
| `installer/` | Claude Code 용 gateway-cli v2 설치 파일(Windows `.exe`, Linux `.deb`) 빌드 | 한 줄 설치 `irm https://llm-api.<도메인>/install.ps1 \| iex` (guides/05) |
| `gateway-clients/` | Docker 컨테이너 안에서 Claude Code / Codex 실행 | 사용자 PC 에 직접 설치 |
| `deployment-tui/` | 대화형 배포 도구(TUI) | guides/03 의 명령 순서 |
| `deployment-scripts/provision_bedrock_invocation_logging.py` | Bedrock 호출 로깅을 스크립트로 켜기 | Terraform `enable_bedrock_invocation_logging` |
| `deployment-scripts/provision_cowork_cross_account_role.sh`, `create_cowork_mantle_iam.sh` | Cowork 를 다른 AWS 계정의 Mantle 로 보내는 IAM 구성 | 한 계정 Bedrock native (마이그레이션 0046) |
| `deployment-scripts/smoke-test.sh` | 배포 후 점검 스크립트 | guides/03-7 확인 절차 |
| `deployment-scripts/check-safeguards-passthrough.py` | 응답 안전 장치 점검 | — |
| `deployment-scripts/deploy-tui.sh` | 위 TUI 실행 | — |

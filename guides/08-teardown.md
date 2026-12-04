# 8. 삭제 (비용 중단)

테스트가 끝났거나 더 쓰지 않을 때 모든 리소스를 지웁니다. **DB(사용자·키·사용량 기록)도 함께 사라집니다.**

> ⚠️ 이 스크립트는 아직 실제 삭제로 검증하지 않았습니다(이 리포의 검증 환경이 운영 중이라서).
> 각 단계를 출력하며 진행하니, 오류가 나면 메시지를 보고 그 단계부터 다시 실행하면 됩니다. 스크립트는 다시 실행해도 안전합니다.

## 한 번에 지우기

리포 루트에서 (Windows 는 Git Bash, 작업 서버라면 tmux 안에서):

```bash
bash deployment/scripts/teardown.sh prod
```

확인 문구(`delete-prod`)를 입력하면 아래 순서로 진행합니다. 20~40분 걸립니다.

| 순서 | 하는 일 | 왜 먼저 하나 |
|---|---|---|
| 1 | Helm 릴리스 삭제 (서비스·관측 스택) → ALB 자동 삭제 대기 | ALB 가 남아 있으면 VPC 가 안 지워짐 |
| 2 | Route 53 A 레코드 3개 삭제 | `install-eks.sh` 가 만든 것이라 Terraform 이 모름 |
| 3 | BI 챗 Runtime·Code Interpreter, 웹서치 Gateway 삭제 | 스크립트로 만든 것 |
| 4 | Aurora 삭제 방지 해제 | prod 는 실수 방지로 켜져 있음 |
| 5 | 호출 로그 S3 버킷: **보관(k)** 또는 **비우고 삭제(d)** 선택 | 감사 데이터라 자동으로 지우지 않음 |
| 6 | `terraform destroy` | |

## 끝난 뒤 남는 것

| 남는 것 | 비용 | 지우는 방법 |
|---|---|---|
| Aurora 최종 스냅샷 (prod) | 스토리지 요금 | `aws rds describe-db-cluster-snapshots --snapshot-type manual` 로 확인 후 `aws rds delete-db-cluster-snapshot --db-cluster-snapshot-identifier <이름>` |
| Terraform 상태 버킷 / 잠금 테이블 | 거의 없음 | 다시 배포할 계획이 없을 때만 S3 콘솔에서 버킷 비우고 삭제, DynamoDB 테이블 삭제 |
| 호출 로그 버킷 (5단계에서 `k` 선택 시) | S3 요금 | 보관 기간이 지나면 S3 콘솔에서 삭제 |
| 사용자 PC 설정 | — | 각 PC 에서 `irm https://llm-api.<도메인>/uninstall.ps1 \| iex` (도메인이 지워지기 **전에** 실행) |
| 작업 서버(점프 호스트) | EC2 요금 | 게이트웨이를 다 지운 **다음** CloudFormation 에서 `llm-gateway-jumphost` 스택 삭제 |

## 일부만 지우고 싶다면

- **서비스만 내리기**(인프라 유지): `helm uninstall llm-gateway -n llm-gateway` — EKS·DB·Valkey 비용은 계속 나갑니다.
- **웹서치만**: `uv run --no-project --with boto3 python deployment/scripts/provision_agentcore_websearch.py teardown` 후 `install-eks.sh`.
- **BI 챗만**: `terraform.tfvars` 의 `enable_chat_agent`, `enable_chat_db_tools` 를 `false` 로 바꾸기 **전에** AgentCore 콘솔에서
  Runtime 과 Code Interpreter 를 먼저 지우고, `terraform apply` → `install-eks.sh`.

## 문제가 생기면

- `terraform destroy` 가 `DependencyViolation`(VPC/서브넷/보안 그룹)으로 멈춤 — 남은 ALB 나 네트워크 인터페이스가 원인입니다.
  EC2 콘솔 > 로드 밸런서에서 `k8s-llmgatewa...` 를 지운 뒤 다시 실행하세요. Lambda(BI 챗) 네트워크 인터페이스는 지워지는 데 최대 20분 걸리기도 합니다.
- `BucketNotEmpty` — 5단계에서 `d` 를 고르거나, S3 콘솔에서 버킷을 비운 뒤 다시 실행하세요.
- `InvalidParameterCombination ... deletion protection` — 4단계가 아직 반영 전입니다. 1분 뒤 다시 실행하세요.

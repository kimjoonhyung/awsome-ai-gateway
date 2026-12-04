# 5. 사용자 PC 연결 — Claude Code · Cowork (한 줄 설치)

사용자는 **명령 한 줄**만 실행하면 됩니다. 관리자 권한도, 파일 다운로드도 필요 없습니다.
설치 스크립트는 게이트웨이(`https://llm-api.<도메인>`)가 이 배포의 접속 정보를 채워서 직접 내려줍니다.

| OS | 명령 |
|---|---|
| **Windows** (PowerShell) | `irm https://llm-api.<도메인>/install.ps1 \| iex` |
| **macOS / Linux / WSL** (터미널) | `curl -fsSL https://llm-api.<도메인>/install.sh \| bash` |

> 관리자는 위 명령에서 `<도메인>` 을 실제 도메인으로 바꿔 사용자에게 안내하면 됩니다(예: `irm https://llm-api.example.com/install.ps1 | iex`).

## 설치 스크립트가 하는 일

1. **uv**(파이썬 도구 설치기)와 **Claude Code** 가 없으면 설치합니다.
2. **gateway-cli**(로그인·키 발급 도구)를 설치합니다.
3. **브라우저로 회사 계정 로그인** — 사용자가 하는 유일한 조작입니다. 처음이면 임시 비밀번호로 로그인한 뒤 새 비밀번호를 정합니다.
4. 키를 한 번 발급받아 연결을 확인합니다(이때 게이트웨이에 사용자가 등록되고 팀이 배정됩니다).
5. **Claude Code** 를 게이트웨이에 연결합니다 — `~/.claude/settings.json` 에 게이트웨이 주소·키 자동 발급·모델을 씁니다(기존 설정은 보존).
6. (Windows) **Cowork 연결** — Claude Desktop 이 있으면 바로 연결하고, 없으면 *"지금 설치할까요? (Y/n)"* 라고 물어
   winget 으로 설치한 뒤 연결합니다. 이 단계에서만 Windows 확인 창(UAC)이 한 번 뜹니다. Claude Desktop 은 자동으로 다시 시작됩니다.

> **이미 설치된 프로그램은 건드리지 않습니다.** Claude Code·Claude Desktop 이 어떤 버전·어떤 방식(Microsoft Store, 직접 다운로드,
> winget)으로 깔려 있든 그대로 두고 설정만 씁니다. 없을 때만 설치하므로 버전이 내려가는 일은 없습니다.
> (Store 판과 설치 파일 판은 버전 번호 체계가 달라 숫자 비교는 하지 않습니다. 업데이트는 앱 자체 업데이트나 `winget upgrade Anthropic.Claude` 로.)

키는 1시간짜리이고 Claude Code·Cowork 가 필요할 때 자동으로 새로 받습니다. 로그인은 약 7일마다 한 번 다시 하면 됩니다(같은 명령 재실행).
Claude Code 와 Cowork 는 **로그인을 공유**합니다.

## Windows

1. 시작 메뉴에서 **PowerShell** 을 엽니다(관리자 권한 아님).
2. 실행:
   ```powershell
   irm https://llm-api.<도메인>/install.ps1 | iex
   ```
3. 브라우저가 열리면 회사 계정으로 로그인합니다. "로그인 완료" 페이지가 보이면 창을 닫아도 됩니다.
4. Claude Desktop 이 없으면 설치할지 묻습니다(Enter = 설치). 이어서 "Cowork 설정을 쓰려면 관리자 확인 창에서 '예'" 안내와 함께 확인 창이 뜹니다 → **예**.
5. `완료!` 가 나오면 **새 PowerShell 창**에서 `claude` 를 실행합니다.

```
==> 1/6 uv 확인
    uv OK
==> 2/6 Claude Code 확인
    Claude Code OK
==> 3/6 gateway-cli 설치
    gateway-cli OK
==> 4/6 회사 계정 로그인 — 브라우저가 열립니다
    로그인 + 키 발급 OK (게이트웨이에 사용자 등록됨)
==> 5/6 Claude Code 연결 (~\.claude\settings.json)
    Claude Code OK
==> 6/6 Cowork (Claude Desktop)
    Cowork 설정 OK
완료! 새 PowerShell 창을 열고 'claude' 를 실행하세요.
```

> Claude Code 를 Windows 에서 처음 쓰는 경우 Git for Windows 가 필요할 수 있습니다(`winget install --id Git.Git -e`).

## macOS / Linux / WSL

```bash
curl -fsSL https://llm-api.<도메인>/install.sh | bash
```

브라우저 로그인 후 `완료!` 가 나오면 새 터미널에서 `claude` 를 실행합니다. sudo 는 필요 없습니다.

- **브라우저가 없는 서버**: 로그인은 `localhost:8090` 으로 돌아와야 합니다. `ssh -L 8090:localhost:8090 <서버>` 로 접속한 뒤
  명령을 실행하고, 출력된 URL 을 내 PC 브라우저에서 여세요.
- **Cowork(macOS)**: 자동 연결은 현재 Windows 만 지원합니다.

> **Claude Desktop 화면의 이름**은 PC(Windows) 계정 이름으로 표시되고 조직도 기본값으로 보입니다. 게이트웨이 모드에서는
> Anthropic 계정에 로그인하지 않기 때문입니다. 예산·사용량·권한은 **브라우저로 로그인한 회사 계정** 기준이며,
> 관리 콘솔에도 그 이메일로 기록됩니다.

## 잘 연결됐는지 확인

- Claude Code 안에서 `/status` → API 주소가 `https://llm.<도메인>` 이어야 합니다.
- 관리 콘솔 **대시보드** 에 몇 초 안에 요청이 보이고, 앱(client)이 `claude-code` / `cowork` 로 구분됩니다.

## 모델

| Claude Code `/model` | 실제로 쓰이는 모델 |
|---|---|
| Default (recommended) / Opus 5 | `claude-opus-5` (in-region) |
| Sonnet 5 | `claude-sonnet-5` (in-region) |
| (목록에 없음) 배경 작업 — WebFetch 요약, 제목 생성 등 | `claude-sonnet-5` (`ANTHROPIC_SMALL_FAST_MODEL`) |

Claude Code 의 `/model` 에는 **Opus 와 Sonnet 만** 보이도록 제한합니다(설정 `availableModels: ["opus","sonnet"]`).
Haiku 는 게이트웨이에서 꺼져 있으므로 배경 작업은 Sonnet 으로 보냅니다. 이때 `ANTHROPIC_DEFAULT_HAIKU_MODEL` 은 일부러 쓰지 않습니다 —
설정하면 `/model` 에 "Custom Haiku model" 항목이 생기고, 그 항목은 실제 모델(Sonnet) 기준으로 허용돼 숨길 수 없기 때문입니다(실측).
목록에 없는 모델을 `--model` 등으로 지정하면 Claude Code 가 기본 모델(Opus)로 바꿔 보냅니다(실측).

장애·쿼터 초과 시 게이트웨이가 자동으로 `claude-sonnet-5-5` 로 대체합니다. 모델 매핑은 관리자가 바꿀 수 있습니다
([7. 운영](07-operations.md) — `values-eks-fargate-prod.yaml` 의 `adminApi.env.CLIENT_*_MODEL`, 선택지는 `CLIENT_AVAILABLE_MODELS`).
바꾼 뒤에는 `install-eks.sh` 로 반영하고, 사용자는 설치 명령을 한 번 다시 실행하면 됩니다.

## 되돌리기 (설치 이전 상태로)

설치와 같은 방식으로 **한 줄**입니다.

| OS | 명령 |
|---|---|
| **Windows** (PowerShell) | `irm https://llm-api.<도메인>/uninstall.ps1 \| iex` |
| **macOS / Linux / WSL** | `curl -fsSL https://llm-api.<도메인>/uninstall.sh \| bash` |

해제 스크립트가 하는 일:
- Claude Code 설정(`~/.claude/settings.json`)을 **설치 전 상태로 복원** — 원래 없던 값은 지우고 덮어쓴 값은 되돌립니다(다른 설정은 그대로).
- 로그인 토큰·키 캐시, 접속 정보 파일(`~/.gateway-cli`), gateway-cli 도구 삭제
- (Windows) Cowork 정책 레지스트리에서 **이 도구가 넣은 값 6개만** 삭제하고 Claude Desktop 재시작
- 예전 방식(zip 꾸러미의 PC 전체 설정, Cowork 설치 파일)으로 설치한 것도 찾아서 함께 제거
- 관리자 권한이 필요한 항목이 있을 때만 확인 창(Windows UAC / macOS·Linux sudo)이 한 번 뜹니다.

uv 와 Claude Code 자체는 지우지 않습니다. 처음 덮어쓰기 전의 `settings.json` 은
`settings.json.gateway-backup-<숫자>` 로도 남아 있습니다.

## 자주 묻는 것

- **`/status` 에 게이트웨이 주소가 안 보인다 / 관리 콘솔에 기록이 안 남는다** — 환경변수 `ANTHROPIC_API_KEY` 나
  `ANTHROPIC_BASE_URL` 이 PC 에 따로 설정돼 있으면 그쪽이 우선할 수 있습니다. 지우고 새 창에서 다시 실행하세요.
  (`CLAUDE_CODE_USE_BEDROCK` / `CLAUDE_CODE_USE_VERTEX` 는 설치 스크립트가 자동으로 꺼 둡니다.)
- **"Run: gateway-cli login"** — 로그인 만료(약 7일). 설치 명령을 다시 실행하거나 `gateway-cli login`.
- **429 Budget limit exceeded** — 팀 예산이 없거나 소진. 관리자에게 문의([4-5](04-first-admin.md#4-5-팀-예산-설정-필수)).
- **404 Model '...' is inactive** — 꺼진 모델. `/model` 에서 Opus 나 Sonnet 을 고르세요.
- 그 밖에는 [문제 해결](troubleshooting.md#사용자-pc).

---

## 방화벽·프록시 허용 목록 (사용자 PC)

사용자 PC 에서 나가는 방향 TCP 443 만 필요합니다. `<도메인>` 은 게이트웨이 도메인, `<리전>` 은 배포 리전입니다.

| 용도 | 주소 | 언제 |
|---|---|---|
| **게이트웨이 (모델 호출)** | `llm.<도메인>` | 항상 |
| **로그인·키 발급·설치 스크립트** | `llm-api.<도메인>` | 설치할 때, 키 갱신(1시간마다) |
| **회사 계정 로그인 화면** | `<프로젝트>-<환경>-<…>.auth.<리전>.amazoncognito.com` (`terraform output cognito_hosted_ui_domain`) | 로그인할 때 |
| 로그인 토큰 확인·갱신 | `cognito-idp.<리전>.amazonaws.com` | 로그인할 때, 토큰 갱신 |
| 관리 콘솔 (관리자만) | `llm-admin.<도메인>` | 브라우저 |
| uv 설치 | `astral.sh`, `github.com`, `objects.githubusercontent.com` | 처음 설치할 때(없을 때만) |
| gateway-cli 의존 패키지 | `pypi.org`, `files.pythonhosted.org` | 설치할 때 |
| Claude Code / Claude Desktop 설치 | `claude.ai`, `downloads.claude.ai` (Desktop 을 winget 으로 받을 때 winget 원본 `cdn.winget.microsoft.com` 포함) | 처음 설치할 때(없을 때만) |

- 로그인 마지막 단계는 브라우저가 **`http://localhost:8090/callback`** 으로 돌아옵니다. 내 PC 안의 주소라 방화벽은 상관없지만,
  보안 프로그램이 로컬 포트 8090 을 막으면 로그인이 끝나지 않습니다.
- 사내 프록시 뒤라면 `HTTPS_PROXY` 를 설정하고, TLS 를 사내 인증서로 다시 서명한다면 `NODE_EXTRA_CA_CERTS=<사내 루트 CA.pem>`
  (Claude Code), `SSL_CERT_FILE` / `REQUESTS_CA_BUNDLE` (gateway-cli) 도 같은 CA 로 설정하세요.

---

## 부록: 오프라인 꾸러미 / PC 전체(관리자) 설정

인터넷 설치를 쓸 수 없거나, 사용자가 바꿀 수 없게 **PC 전체 관리 설정(managed settings)** 으로 강제하고 싶다면
관리자가 꾸러미(zip)를 만들어 배포할 수 있습니다.

```bash
py deployment/scripts/make_client_bundle.py          # → deployment/dist/llm-gateway-client-<env>-<날짜>.zip
```

사용자는 zip 을 풀고 **관리자 권한** PowerShell 에서 `powershell -ExecutionPolicy Bypass -File .\onboard-windows.ps1`
(macOS/Linux: `bash onboard-macos-linux.sh`, sudo 필요)을 실행합니다. Cowork 는 [6. Cowork 설치 파일](06-connect-cowork.md)을 씁니다.

# 6. Cowork 설치 파일 (선택) — Windows

> **대부분은 이 문서가 필요 없습니다.** [5. 한 줄 설치](05-connect-claude-code.md)가 Claude Desktop 을 찾아 Cowork 까지 연결합니다.
> 이 문서는 인터넷 설치를 쓸 수 없거나, SCCM/Intune 등으로 **설치 파일을 대량 배포**해야 할 때를 위한 것입니다.
> 두 방식을 섞지 마세요 — 바꾸려면 먼저 `irm https://llm-api.<도메인>/uninstall.ps1 | iex` 로 정리합니다.

Cowork 는 Claude Desktop 앱의 기능입니다. 앱이 게이트웨이를 쓰도록 하려면 Windows 용 **Cowork 설치 파일**
(`gateway-cli-cowork-setup-<버전>.exe`)을 관리자가 한 번 빌드해 사용자에게 나눠 줍니다.

> 현재 패키지로 제공되는 것은 **Windows x64** 뿐입니다. (macOS 용 코드는 있지만 패키지 빌드가 없습니다.)

## 6-1. 관리자: 설치 파일 빌드 (Windows PC, 1회)

**준비물** (PowerShell, 설치 후 창을 새로 여세요):

```powershell
winget install --id Python.Python.3.12 -e       # 빌드 도구는 Python 3.11~3.13 을 찾습니다
winget install --id JRSoftware.InnoSetup -e     # 단일 setup.exe 를 만드는 도구
```

**빌드 설정 만들기** — 리포 루트의 Git Bash 에서. Terraform 출력값으로 설정 파일을 자동 생성합니다:

```bash
py deployment/scripts/make_client_bundle.py --cowork
```

`cowork-installer/installer/packaging/site-config.json` 이 생깁니다(커밋되지 않음).

```json
{
  "oidcIssuerUrl": "https://cognito-idp.<리전>.amazonaws.com/<풀 ID>",
  "oidcClientId": "<클라이언트 ID>",
  "gatewayUrl": "https://llm.<도메인>",
  "adminApiUrl": "https://llm-api.<도메인>",
  "coworkGatewayHttpsUrl": "https://llm.<도메인>",
  "coworkModels": "claude-opus-5,claude-sonnet-5",
  ...
}
```

- `coworkGatewayHttpsUrl` 은 **공개 인증서가 있는 HTTPS** 주소여야 합니다(앱이 HTTP·사설 인증서를 거부). 이 배포의 `llm.<도메인>` 은 ACM 인증서라 그대로 됩니다.
- `coworkModels` 는 Cowork 화면에 보일 모델 목록입니다(첫 항목이 기본). `--cowork-models` 로 바꿀 수 있습니다.
- 사내 프록시가 TLS 를 가로채는 환경이면 `caBundle` 에 사내 루트 CA(PEM) 경로를, `expectedCaSha256` 에 그 지문을 넣으세요.

**빌드** — PowerShell 에서:

```powershell
cd <리포 경로>\cowork-installer\installer
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

몇 분 뒤 `dist\installer\gateway-cli-cowork-setup-<버전>.exe` 가 생깁니다. 이 파일 하나를 사용자에게 전달합니다.
(사용자 PC 에는 Python 이 필요 없습니다. 런타임이 함께 들어 있습니다.)

> 서명하지 않은 exe 는 SmartScreen/백신이 경고할 수 있습니다. 배포 전에 사내 코드 서명 인증서로 서명하는 것을 권장합니다
> (`build.ps1 -SignThumbprint <지문>` — `cowork-installer/docs/cowork-build-code-guide.ko.md` §4.3).

## 6-2. 사용자: 설치와 연결

1. **Claude Desktop** 을 설치하고 실행해 **처음 로그인**까지 마칩니다.
2. `gateway-cli-cowork-setup-<버전>.exe` 를 실행해 설치합니다("Add to PATH" 체크 유지).
3. **본인 계정으로** PowerShell 을 **관리자 권한으로** 엽니다 (다른 관리자 계정·SYSTEM 으로 실행하면 설정이 다른 사용자에게 기록됩니다).
4. 실행:
   ```powershell
   gateway-cli-cowork login     # 브라우저로 회사 계정 로그인
   gateway-cli-cowork setup     # Claude Desktop 설정 기록 + 앱 재시작
   gateway-cli-cowork verify    # 설정 확인
   ```
5. Claude Desktop 의 **Cowork** 탭에서 모델을 고르고 대화를 시작합니다.

정상이면 `verify` 끝에 **`Cowork gateway setup looks healthy.`** 가 나옵니다(실측 출력 일부):

```
  Base URL:       https://llm.<도메인>
  Models:         claude-opus-5, claude-sonnet-5
  Credential:     helper-script
  Registry scope: HKLM (machine-wide, all users)
  wrote 6 gateway keys to HKLM\SOFTWARE\Policies\Claude
Claude Desktop relaunched
...
  [✓] cowork-config  — provider=gateway, 6 inference keys set
  [✓] cowork-inference-url — reachable (HTTP 401)     ← 키 없이 찔러 본 것이라 401 이 정상
Cowork gateway setup looks healthy.
```

> **설정 범위:** 관리자 PowerShell 에서 `setup` 하면 기본으로 **PC 전체(HKLM)** 에 기록돼 그 PC 의 모든 Windows 사용자에게 적용됩니다.
> 공용 PC 라 사용자마다 따로 하려면 `gateway-cli-cowork setup --scope user` 를 쓰세요(HKLM 에 값이 있으면 사용자별 값은 무시됩니다).
>
> `verify` 의 `proxy:HTTP_PROXY ... (expected http://proxy.example.com:8080 ...)` 는 사내 프록시 예시 문구일 뿐이라 무시해도 됩니다.

> Claude Code 를 이미 연결한 사용자라도 `gateway-cli-cowork login` 은 따로 한 번 해야 합니다(도구가 별개).

## 되돌리기

| 하고 싶은 것 | 명령 |
|---|---|
| 게이트웨이 설정만 해제 | `gateway-cli-cowork disable` |
| 이 도구가 바꾼 것 전부 원복(설정·CA·토큰) | `gateway-cli-cowork clear` |
| 프로그램 삭제 | 설정 > 앱 > "Gateway CLI Cowork" 제거 (또는 `gateway-cli-cowork uninstall --clear-first`) |

## 문제가 생기면

| 증상 | 해결 |
|---|---|
| 앱이 게이트웨이를 안 씀 | `setup` 을 본인 세션의 관리자 PowerShell 에서 다시 실행. `HKLM\SOFTWARE\Policies\Claude` 에 값이 있으면 그것이 우선하므로 관리자에게 제거 요청 |
| Cowork 세션이 시작되지 않음 | `downloads.claude.ai:443` 이 방화벽/프록시에서 막혔는지 확인 |
| `429 Budget limit exceeded` | 팀 예산 확인([4-5](04-first-admin.md#4-5-팀-예산-설정-필수)). 앱(client)별 예산을 쓴다면 Cowork 예산도 확인 |
| TLS 오류(사내망) | 사내 프록시 CA 를 `site-config.json` 의 `caBundle` 로 넣어 다시 빌드 |

상세 문서(빌드 옵션, 무인 설치, 백업): `cowork-installer/docs/cowork-build-code-guide.ko.md`

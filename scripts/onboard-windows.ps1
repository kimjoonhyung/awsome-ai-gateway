# LLM Gateway — Claude Code 연결 (Windows)
#
# 사용법: 클라이언트 꾸러미를 푼 폴더에서 "관리자 권한" PowerShell 을 열고
#   powershell -ExecutionPolicy Bypass -File .\onboard-windows.ps1
#
# 하는 일:
#   1) gateway.env(운영자가 꾸러미에 넣어 준 접속 정보)를 읽는다
#   2) gateway-cli 를 uv 로 설치한다
#   3) 브라우저로 회사 계정(Cognito) 로그인
#   4) Claude Code 가 게이트웨이를 쓰도록 설정한다
#      (C:\Program Files\ClaudeCode\managed-settings.d 에 쓰므로 관리자 권한 필요)
# 되돌리기: gateway-cli disable
# Windows PowerShell 5.1 은 외부 프로그램(uv 등)이 stderr 에 쓴 안내 문구도 오류로 취급한다.
# "Stop" 이면 그 자리에서 스크립트가 끝나므로, 외부 프로그램 결과는 $LASTEXITCODE 로만 판단한다.
$ErrorActionPreference = "Continue"
function Log($m) { Write-Host "[onboard] $m" -ForegroundColor Cyan }
function Fail($m) { Write-Host "[onboard:err] $m" -ForegroundColor Red; exit 1 }

$here = Split-Path -Parent $MyInvocation.MyCommand.Path

# 0) 관리자 권한 확인
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
  [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { Fail "관리자 권한 PowerShell 에서 실행하세요 (시작 메뉴 > PowerShell 우클릭 > 관리자 권한으로 실행)." }

# 1) 접속 정보 — gateway.env (KEY=VALUE) 를 읽는다. 이미 설정된 환경변수가 우선.
$envFile = Join-Path $here "gateway.env"
if (Test-Path $envFile) {
  foreach ($line in Get-Content $envFile -Encoding UTF8) {
    if ($line -match '^\s*([A-Z_][A-Z0-9_]*)\s*=\s*"?([^"]*)"?\s*$') {
      if (-not [Environment]::GetEnvironmentVariable($Matches[1])) {
        [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2], "Process")
      }
    }
  }
}
$need = "ANTHROPIC_BASE_URL", "ADMIN_API_URL", "OIDC_ISSUER_URL", "OIDC_CLIENT_ID"
$missing = $need | Where-Object { -not [Environment]::GetEnvironmentVariable($_) }
if ($missing) { Fail "접속 정보가 없습니다: $($missing -join ', '). 운영자에게 받은 gateway.env 를 같은 폴더에 두세요." }

# 2) 사전 도구 + gateway-cli 설치
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  Fail "uv 가 필요합니다. 설치: winget install --id astral-sh.uv -e  (설치 후 PowerShell 을 새로 여세요)"
}
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
  Fail "Claude Code 가 필요합니다. 설치: irm https://claude.ai/install.ps1 | iex  (설치 후 PowerShell 을 새로 여세요)"
}
$cliSrc = Join-Path $here "gateway-cli"
if (-not (Test-Path $cliSrc)) { $cliSrc = Join-Path (Split-Path -Parent $here) "gateway-cli" }  # 리포 안에서 실행한 경우
Log "gateway-cli 설치 (uv tool, 제거: uv tool uninstall gateway-cli)"
uv tool install --force $cliSrc 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { Fail "gateway-cli 설치 실패 (uv tool install --force $cliSrc 를 직접 실행해 오류를 확인하세요)" }
uv tool update-shell 2>&1 | Out-Null
$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"

try {
  $r = Invoke-WebRequest -Uri "$($env:ANTHROPIC_BASE_URL.TrimEnd('/'))/health" -UseBasicParsing -TimeoutSec 10
  Log "게이트웨이 연결 확인: $($r.StatusCode)"
} catch { Write-Host "[onboard] 게이트웨이 연결 확인 실패(계속 진행): $($_.Exception.Message)" -ForegroundColor Yellow }

# 3) 로그인
Log "회사 계정 로그인 — 브라우저가 열립니다"
gateway-cli login --issuer-url $env:OIDC_ISSUER_URL --client-id $env:OIDC_CLIENT_ID
if ($LASTEXITCODE -ne 0) { Fail "로그인 실패" }

# 키를 한 번 발급받는다 — 이때 게이트웨이에 사용자가 등록된다(관리 콘솔 로그인 전 필수).
Log "게이트웨이 키 발급 확인"
$env:GATEWAY_CLI_GATEWAY_URL = $env:ADMIN_API_URL
api-key-helper 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) { Fail "키 발급 실패. 위 메시지를 운영자에게 전달하세요" }
Log "키 발급 OK — 게이트웨이에 사용자 등록 완료"

# 4) Claude Code 설정
$setupArgs = @("setup", "--gateway-url", $env:ANTHROPIC_BASE_URL, "--admin-api-url", $env:ADMIN_API_URL,
               "--issuer-url", $env:OIDC_ISSUER_URL, "--client-id", $env:OIDC_CLIENT_ID)
if ($env:GATEWAY_MODEL)        { $setupArgs += @("--model", $env:GATEWAY_MODEL) }
if ($env:GATEWAY_OPUS_MODEL)   { $setupArgs += @("--opus-model", $env:GATEWAY_OPUS_MODEL) }
if ($env:GATEWAY_SONNET_MODEL) { $setupArgs += @("--sonnet-model", $env:GATEWAY_SONNET_MODEL) }
if ($env:GATEWAY_HAIKU_MODEL)  { $setupArgs += @("--haiku-model", $env:GATEWAY_HAIKU_MODEL) }
Log "Claude Code 설정"
gateway-cli @setupArgs
if ($LASTEXITCODE -ne 0) { Fail "설정 실패" }

Log "완료! 새 PowerShell(관리자 아님)에서 'claude' 를 실행하세요. 되돌리기: gateway-cli disable"

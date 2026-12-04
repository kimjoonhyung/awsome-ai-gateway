#!/usr/bin/env python3
"""사용자에게 나눠 줄 "클라이언트 꾸러미"(zip)를 만든다.

꾸러미에는 사용자가 Claude Code 를 게이트웨이에 연결하는 데 필요한 것이 모두 들어 있다.
    gateway.env             접속 정보 (게이트웨이 주소, Cognito issuer / client id, 모델)
    gateway-cli/            로그인·VK 발급 도구 소스 (uv 로 설치)
    onboard-windows.ps1     Windows 연결 스크립트
    onboard-macos-linux.sh  macOS / Linux 연결 스크립트
    README.txt              사용자 안내

접속 정보는 terraform output 에서 읽는다. 비밀 값은 들어가지 않는다(전부 공개 설정값).

사용법 (리포 루트에서):
    macOS / Linux : python3 deployment/scripts/make_client_bundle.py
    Windows       : py deployment\\scripts\\make_client_bundle.py

옵션:
    --env prod                  terraform 환경 (기본 prod)
    --model claude-opus-5       Claude Code 기본 모델
    --opus-model / --sonnet-model / --haiku-model   슬롯별 모델 alias
    --upload                    S3(빌드 버킷)에 올리고 7일짜리 다운로드 링크를 출력
    --cowork                    Cowork 설치 파일 빌드용 설정(cowork-installer/installer/packaging/site-config.json)도 쓴다
    --cowork-models a,b         Cowork 모델 목록(첫 항목이 기본). 기본: claude-opus-5,claude-sonnet-5
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SKIP_DIRS = {".venv", "__pycache__", ".pytest_cache", "tests", "dist", "build", ".ruff_cache", ".mypy_cache"}

README = """LLM Gateway — Claude Code 연결 꾸러미
=====================================

준비물
  - Claude Code (설치 안내: https://docs.claude.com/claude-code)
  - uv          (Windows: winget install --id astral-sh.uv -e
                 macOS/Linux: curl -LsSf https://astral.sh/uv/install.sh | sh)

연결하기
  Windows : 이 폴더에서 "관리자 권한" PowerShell 을 열고
            powershell -ExecutionPolicy Bypass -File .\\onboard-windows.ps1
  macOS / Linux :
            bash onboard-macos-linux.sh

  브라우저가 열리면 회사 계정으로 로그인하세요. 끝나면 새 터미널에서 claude 를 실행합니다.

되돌리기 : gateway-cli disable
게이트웨이 : {gateway}
"""


def run(cmd: list[str], cwd: Path | None = None) -> str:
    exe = shutil.which(cmd[0])
    if not exe:
        sys.exit(f"❌ '{cmd[0]}' 을(를) 찾을 수 없습니다.")
    out = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, encoding="utf-8", cwd=cwd)
    if out.returncode != 0:
        sys.exit(f"❌ {' '.join(cmd[:3])} 실패:\n{out.stderr.strip()}")
    return out.stdout


def main() -> None:
    sys.stdout.reconfigure(line_buffering=True)
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--env", default="prod")
    p.add_argument("--model", default="claude-opus-5")
    p.add_argument("--opus-model", default="claude-opus-5")
    p.add_argument("--sonnet-model", default="claude-sonnet-5")
    # Claude Code 는 배경 작업에 haiku 슬롯을 쓴다. 게이트웨이에서 활성인 모델로 연결해야 한다.
    p.add_argument("--haiku-model", default="claude-sonnet-5")
    p.add_argument("--upload", action="store_true")
    p.add_argument("--cowork", action="store_true")
    p.add_argument("--cowork-models", default="claude-opus-5,claude-sonnet-5")
    a = p.parse_args()

    tf_dir = REPO_ROOT / "deployment" / "terraform" / "environments" / f"llm-gateway-{a.env}"
    o = {k: v.get("value") for k, v in json.loads(run(["terraform", "output", "-json"], cwd=tf_dir)).items()}
    hosts = o.get("hostnames") or {}
    if not hosts:
        sys.exit("❌ terraform output hostnames 가 비어 있습니다(domain_name 미설정). 도메인 없이는 Claude Code/Cowork 가 HTTPS 로 접속할 수 없습니다.")

    values = {
        "ANTHROPIC_BASE_URL": f"https://{hosts['gateway']}",
        "ADMIN_API_URL": f"https://{hosts['admin_api']}",
        "OIDC_ISSUER_URL": o["cognito_issuer_url"],
        "OIDC_CLIENT_ID": o["cognito_client_id"],
        "GATEWAY_MODEL": a.model,
        "GATEWAY_OPUS_MODEL": a.opus_model,
        "GATEWAY_SONNET_MODEL": a.sonnet_model,
        "GATEWAY_HAIKU_MODEL": a.haiku_model,
    }
    env_text = "# LLM Gateway 접속 정보 — make_client_bundle.py 가 생성\n" + "".join(
        f"{k}={v}\n" for k, v in values.items()
    )

    stamp = dt.datetime.now().strftime("%Y%m%d")
    dist = REPO_ROOT / "deployment" / "dist"
    dist.mkdir(exist_ok=True)
    out = dist / f"llm-gateway-client-{a.env}-{stamp}.zip"
    top = "llm-gateway-client"

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{top}/gateway.env", env_text)
        zf.writestr(f"{top}/README.txt", README.format(gateway=values["ANTHROPIC_BASE_URL"]))
        # PowerShell 5.1 은 BOM 없는 UTF-8 을 ANSI 로 읽어 한글이 깨진다 → BOM 을 붙인다.
        ps1 = (REPO_ROOT / "scripts" / "onboard-windows.ps1").read_text(encoding="utf-8-sig")
        zf.writestr(f"{top}/onboard-windows.ps1", "\ufeff" + ps1)
        sh = zipfile.ZipInfo(f"{top}/onboard-macos-linux.sh")
        sh.external_attr = 0o100755 << 16
        zf.writestr(sh, (REPO_ROOT / "scripts" / "onboard-macos-linux.sh").read_text(encoding="utf-8"))
        cli = REPO_ROOT / "gateway-cli"
        for root, dirs, files in os.walk(cli):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for f in files:
                if f.endswith(".pyc"):
                    continue
                path = Path(root) / f
                zf.write(path, f"{top}/gateway-cli/{path.relative_to(cli).as_posix()}")

    print(f"✅ 꾸러미: {out}")
    for k, v in values.items():
        print(f"   {k}={v}")

    if a.cowork:
        site = REPO_ROOT / "cowork-installer" / "installer" / "packaging" / "site-config.json"
        site.write_text(json.dumps({
            "oidcIssuerUrl": values["OIDC_ISSUER_URL"],
            "oidcClientId": values["OIDC_CLIENT_ID"],
            "gatewayUrl": values["ANTHROPIC_BASE_URL"],
            "adminApiUrl": values["ADMIN_API_URL"],
            "caBundle": "",
            # Cowork 앱이 추론 요청을 보낼 주소 = gateway-proxy (공개 인증서 HTTPS 필수)
            "coworkGatewayHttpsUrl": values["ANTHROPIC_BASE_URL"],
            "orgUuid": "",
            "expectedCaSha256": "",
            "coworkModels": a.cowork_models,
        }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\n✅ Cowork 빌드 설정: {site}")
        print("   다음: Windows 에서 cowork-installer\\installer 폴더로 가서")
        print("         powershell -ExecutionPolicy Bypass -File packaging\\build.ps1")

    if a.upload:
        account = json.loads(run(["aws", "sts", "get-caller-identity", "--output", "json"]))["Account"]
        bucket = f"llm-gateway-{a.env}-image-build-src-{account}"
        key = f"client/{out.name}"
        run(["aws", "s3", "cp", str(out), f"s3://{bucket}/{key}", "--only-show-errors"])
        url = run(["aws", "s3", "presign", f"s3://{bucket}/{key}", "--expires-in", "604800"]).strip()
        print(f"\n다운로드 링크(7일 유효):\n{url}")


if __name__ == "__main__":
    main()

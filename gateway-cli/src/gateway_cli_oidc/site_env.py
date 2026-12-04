"""설치 스크립트가 남긴 접속 정보 파일(~/.gateway-cli/gateway.env)을 환경변수로 읽는다.

Claude Code 는 settings.json 의 env 블록을 api-key-helper 에 넘겨 주지만, Cowork(Claude
Desktop)는 helper 를 **빈 환경**으로 실행한다. 그래서 helper 가 OIDC issuer / client id /
admin API 주소를 스스로 찾을 수 있어야 한다. 이미 설정된 환경변수가 항상 우선한다.

파일 형식: KEY=VALUE (한 줄에 하나, # 주석 허용, 값의 앞뒤 따옴표는 벗긴다)
경로: $GATEWAY_CLI_SITE_ENV 또는 ~/.gateway-cli/gateway.env
"""
from __future__ import annotations

import os
from pathlib import Path


def site_env_path() -> Path:
    override = os.environ.get("GATEWAY_CLI_SITE_ENV")
    if override:
        return Path(override)
    return Path.home() / ".gateway-cli" / "gateway.env"


def load_site_env() -> dict[str, str]:
    """파일의 값을 os.environ 에 없는 키에만 채운다. 채운 키-값을 돌려준다."""
    path = site_env_path()
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return {}
    applied: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
            applied[key] = value
    return applied

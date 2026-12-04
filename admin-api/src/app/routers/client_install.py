"""사용자 PC 한 줄 설치/해제 — GET /install.ps1, /install.sh, /uninstall.ps1, /uninstall.sh, /install/<wheel>.

사용자는 PowerShell 에서 ``irm https://<admin-api>/install.ps1 | iex``, macOS/Linux 에서
``curl -fsSL https://<admin-api>/install.sh | bash`` 한 줄만 실행한다. 스크립트에는 이 배포의
접속 정보(게이트웨이 주소, OIDC issuer / client id, 모델)가 채워져 내려간다.

인증 없이 공개되는 엔드포인트다. 내려가는 값은 모두 사용자 PC 설정에 그대로 들어가는 공개 값이고,
키·토큰은 사용자가 브라우저로 로그인한 뒤에만 발급된다.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse

from app.core.config import get_settings

router = APIRouter(tags=["Client Install"])

_TEMPLATES = Path(__file__).resolve().parent.parent / "client_install"
_WHEEL_RE = re.compile(r"^gateway_cli-[0-9A-Za-z.+_-]+-py3-none-any\.whl$")
# 템플릿에 들어가는 값은 따옴표 문자열 안에 그대로 박힌다 → 셸/PowerShell 특수문자를 막는다.
_SAFE_RE = re.compile(r"^[0-9A-Za-z:/._\-,@+%=?&]*$")


def _wheel_name() -> str | None:
    d = Path(get_settings().CLIENT_DIST_DIR)
    if not d.is_dir():
        return None
    wheels = sorted(p.name for p in d.iterdir() if _WHEEL_RE.match(p.name))
    return wheels[-1] if wheels else None


def _wheel_digest(name: str) -> str:
    """wheel 내용 해시(앞 12자). 다운로드 URL 에 넣어 uv 캐시를 우회한다.

    uv 는 같은 URL 의 wheel 을 캐시에서 다시 쓴다. 버전(0.1.0)이 같으면 URL 도 같아서, 새로 빌드한
    gateway-cli 가 사용자 PC 에 설치되지 않았다(실측). 내용이 바뀌면 URL 이 바뀌게 한다.
    """
    data = (Path(get_settings().CLIENT_DIST_DIR) / name).read_bytes()
    return hashlib.sha256(data).hexdigest()[:12]


def _values() -> dict[str, str]:
    settings = get_settings()
    admin_api = settings.CLIENT_ADMIN_API_URL.rstrip("/")
    wheel = _wheel_name()
    values = {
        "GATEWAY_URL": settings.CLIENT_GATEWAY_URL.rstrip("/"),
        "ADMIN_API_URL": admin_api,
        "OIDC_ISSUER_URL": settings.OIDC_ISSUER_URL.rstrip("/"),
        "OIDC_CLIENT_ID": settings.CLIENT_OIDC_CLIENT_ID,
        "WHEEL_URL": f"{admin_api}/install/{_wheel_digest(wheel)}/{wheel}" if wheel else "",
        "MODEL": settings.CLIENT_MODEL,
        "OPUS_MODEL": settings.CLIENT_OPUS_MODEL,
        "SONNET_MODEL": settings.CLIENT_SONNET_MODEL,
        "HAIKU_MODEL": settings.CLIENT_HAIKU_MODEL,
        "AVAILABLE_MODELS": settings.CLIENT_AVAILABLE_MODELS.replace(" ", ""),
    }
    missing = [k for k, v in values.items() if not v]
    if missing:
        raise HTTPException(
            status_code=503,
            detail=f"client install is not configured (missing: {', '.join(missing)})",
        )
    bad = [k for k, v in values.items() if not _SAFE_RE.match(v)]
    if bad:
        raise HTTPException(status_code=500, detail=f"client install config has unsafe characters: {', '.join(bad)}")
    models = [m.strip() for m in settings.CLIENT_COWORK_MODELS.split(",") if m.strip()]
    values["COWORK_MODELS_JSON"] = json.dumps(models, separators=(",", ":"))
    return values


def _render(name: str) -> str:
    text = (_TEMPLATES / name).read_text(encoding="utf-8")
    for k, v in _values().items():
        text = text.replace(f"__{k}__", v)
    return text


@router.get("/install.ps1", response_class=PlainTextResponse)
async def install_ps1() -> PlainTextResponse:
    # \ufeff 없이 내려준다 — irm | iex 는 문자열로 실행하므로 BOM 이 필요 없다.
    return PlainTextResponse(_render("install.ps1.tmpl").replace("\n", "\r\n"), media_type="text/plain; charset=utf-8")


@router.get("/install.sh", response_class=PlainTextResponse)
async def install_sh() -> PlainTextResponse:
    return PlainTextResponse(_render("install.sh.tmpl"), media_type="text/x-shellscript; charset=utf-8")


@router.get("/uninstall.ps1", response_class=PlainTextResponse)
async def uninstall_ps1() -> PlainTextResponse:
    return PlainTextResponse(_render("uninstall.ps1.tmpl").replace("\n", "\r\n"), media_type="text/plain; charset=utf-8")


@router.get("/uninstall.sh", response_class=PlainTextResponse)
async def uninstall_sh() -> PlainTextResponse:
    return PlainTextResponse(_render("uninstall.sh.tmpl"), media_type="text/x-shellscript; charset=utf-8")


@router.get("/install/{filename}")
async def install_wheel(filename: str) -> FileResponse:
    if not _WHEEL_RE.match(filename) or filename != _wheel_name():
        raise HTTPException(status_code=404, detail="not found")
    return FileResponse(Path(get_settings().CLIENT_DIST_DIR) / filename, media_type="application/octet-stream")


@router.get("/install/{digest}/{filename}")
async def install_wheel_pinned(digest: str, filename: str) -> FileResponse:
    """내용 해시가 붙은 주소. 현재 wheel 과 해시가 다르면(=옛 주소) 404."""
    if not _WHEEL_RE.match(filename) or filename != _wheel_name() or digest != _wheel_digest(filename):
        raise HTTPException(status_code=404, detail="not found")
    return FileResponse(Path(get_settings().CLIENT_DIST_DIR) / filename, media_type="application/octet-stream")

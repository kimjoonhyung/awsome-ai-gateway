"""GET /install.ps1, /install.sh, /install/<wheel> — 한 줄 설치 엔드포인트."""
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import client_install

WHEEL = "gateway_cli-0.1.0-py3-none-any.whl"


def _settings(dist_dir: str, **over):
    base = dict(
        CLIENT_GATEWAY_URL="https://llm.example.com",
        CLIENT_ADMIN_API_URL="https://llm-api.example.com/",
        OIDC_ISSUER_URL="https://cognito-idp.ap-northeast-2.amazonaws.com/pool",
        CLIENT_OIDC_CLIENT_ID="abc123",
        CLIENT_MODEL="claude-opus-5",
        CLIENT_OPUS_MODEL="claude-opus-5",
        CLIENT_SONNET_MODEL="claude-sonnet-5",
        CLIENT_HAIKU_MODEL="claude-sonnet-5",
        CLIENT_COWORK_MODELS="claude-opus-5, claude-sonnet-5",
        CLIENT_AVAILABLE_MODELS="opus, sonnet",
        CLIENT_DIST_DIR=dist_dir,
    )
    base.update(over)
    return SimpleNamespace(**base)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    (tmp_path / WHEEL).write_bytes(b"wheel-bytes")
    monkeypatch.setattr(client_install, "get_settings", lambda: _settings(str(tmp_path)))
    app = FastAPI()
    app.include_router(client_install.router)
    return TestClient(app)


def test_ps1_is_rendered_with_config(client):
    r = client.get("/install.ps1")
    assert r.status_code == 200
    body = r.text
    assert "__" + "GATEWAY_URL__" not in body
    assert '$GatewayUrl   = "https://llm.example.com"' in body
    import hashlib

    digest = hashlib.sha256(b"wheel-bytes").hexdigest()[:12]
    assert f'$WheelUrl     = "https://llm-api.example.com/install/{digest}/{WHEEL}"' in body
    assert "--refresh-package gateway-cli" in body
    assert """$CoworkModels = '["claude-opus-5","claude-sonnet-5"]'""" in body
    # /model 선택지 — 공백은 지운다
    assert '$Picker       = "opus,sonnet"' in body
    assert "--available-models $Picker" in body
    assert "\r\n" in body


def test_sh_is_rendered_with_config(client):
    r = client.get("/install.sh")
    assert r.status_code == 200
    assert 'CLIENT_ID="abc123"' in r.text
    assert "__" not in r.text.replace("__pycache__", "")


def test_wheel_download_and_unknown_name(client):
    import hashlib

    digest = hashlib.sha256(b"wheel-bytes").hexdigest()[:12]
    assert client.get(f"/install/{digest}/{WHEEL}").content == b"wheel-bytes"
    assert client.get(f"/install/000000000000/{WHEEL}").status_code == 404
    assert client.get(f"/install/{WHEEL}").content == b"wheel-bytes"
    assert client.get("/install/gateway_cli-9.9.9-py3-none-any.whl").status_code == 404
    assert client.get("/install/..%2Fsecret").status_code == 404


def test_not_configured_returns_503(tmp_path, monkeypatch):
    monkeypatch.setattr(client_install, "get_settings", lambda: _settings(str(tmp_path), CLIENT_OIDC_CLIENT_ID=""))
    app = FastAPI()
    app.include_router(client_install.router)
    r = TestClient(app).get("/install.ps1")
    assert r.status_code == 503


def test_unsafe_value_is_rejected(tmp_path, monkeypatch):
    (tmp_path / WHEEL).write_bytes(b"x")
    monkeypatch.setattr(
        client_install, "get_settings", lambda: _settings(str(tmp_path), CLIENT_GATEWAY_URL='https://x"; rm -rf ~')
    )
    app = FastAPI()
    app.include_router(client_install.router)
    assert TestClient(app).get("/install.sh").status_code == 500


def test_uninstall_scripts_are_rendered(client):
    ps1 = client.get("/uninstall.ps1")
    sh = client.get("/uninstall.sh")
    assert ps1.status_code == 200 and sh.status_code == 200
    assert "irm https://llm-api.example.com/install.ps1 | iex" in ps1.text
    assert "gateway-cli disable --scope user" in ps1.text
    assert "curl -fsSL https://llm-api.example.com/install.sh | bash" in sh.text
    assert "__ADMIN_API_URL__" not in ps1.text + sh.text

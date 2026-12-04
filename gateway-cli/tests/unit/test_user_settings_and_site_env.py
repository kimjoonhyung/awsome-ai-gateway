"""사용자 범위 Claude Code 설정(cli.user_settings)과 접속 정보 파일(site_env) 검증."""
import json

import pytest

from cli import user_settings
from gateway_cli_oidc import site_env


@pytest.fixture()
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setattr(user_settings.Path, "home", classmethod(lambda cls: tmp_path))
    return tmp_path


DOC = {
    "_comment": "x",
    "env": {"ANTHROPIC_BASE_URL": "https://gw", "OIDC_CLIENT_ID": "abc"},
    "apiKeyHelper": "/bin/api-key-helper",
    "statusLine": {"type": "command", "command": "statusline"},
}


def _read(home):
    return json.loads((home / "claude" / "settings.json").read_text(encoding="utf-8"))


def test_write_then_remove_restores_original(home):
    path = home / "claude" / "settings.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"theme": "dark", "env": {"FOO": "1", "ANTHROPIC_BASE_URL": "old"}}), encoding="utf-8")

    user_settings.write_user_settings(DOC)
    s = _read(home)
    assert s["theme"] == "dark"
    assert s["env"] == {"FOO": "1", "ANTHROPIC_BASE_URL": "https://gw", "OIDC_CLIENT_ID": "abc"}
    assert s["apiKeyHelper"] == "/bin/api-key-helper"
    assert "_comment" not in s
    assert user_settings.is_user_scope_enabled()

    # 재적용해도 원래 값 기록은 바뀌지 않는다
    user_settings.write_user_settings(DOC)

    user_settings.remove_user_settings()
    s = _read(home)
    assert s == {"theme": "dark", "env": {"FOO": "1", "ANTHROPIC_BASE_URL": "old"}}
    assert not user_settings.is_user_scope_enabled()


def test_write_without_existing_file(home):
    user_settings.write_user_settings(DOC)
    assert _read(home)["env"]["ANTHROPIC_BASE_URL"] == "https://gw"
    user_settings.remove_user_settings()
    assert _read(home) == {}


def test_remove_when_never_enabled(home):
    assert user_settings.remove_user_settings() is None


def test_site_env_fills_missing_only(tmp_path, monkeypatch):
    f = tmp_path / "gateway.env"
    f.write_text('# comment\nOIDC_ISSUER_URL="https://idp"\nOIDC_CLIENT_ID=abc\n', encoding="utf-8")
    monkeypatch.setenv("GATEWAY_CLI_SITE_ENV", str(f))
    monkeypatch.delenv("OIDC_ISSUER_URL", raising=False)
    monkeypatch.setenv("OIDC_CLIENT_ID", "from-env")

    import os

    try:
        applied = site_env.load_site_env()

        assert applied == {"OIDC_ISSUER_URL": "https://idp"}
        assert os.environ["OIDC_ISSUER_URL"] == "https://idp"
        assert os.environ["OIDC_CLIENT_ID"] == "from-env"
    finally:
        # load_site_env 는 os.environ 에 직접 쓴다 → 다른 테스트로 새지 않게 지운다
        os.environ.pop("OIDC_ISSUER_URL", None)


def test_site_env_missing_file(tmp_path, monkeypatch):
    monkeypatch.setenv("GATEWAY_CLI_SITE_ENV", str(tmp_path / "nope.env"))
    assert site_env.load_site_env() == {}


def test_cli_group_loads_site_env(tmp_path, monkeypatch):
    """콘솔 스크립트 진입점(cli.main:cli)을 거쳐도 접속 정보 파일이 읽혀야 한다(회귀: main() 에만 있었음)."""
    import os

    from click.testing import CliRunner

    from cli.main import cli

    f = tmp_path / "gateway.env"
    f.write_text("OIDC_ISSUER_URL=https://idp.example\n", encoding="utf-8")
    monkeypatch.setenv("GATEWAY_CLI_SITE_ENV", str(f))
    monkeypatch.delenv("OIDC_ISSUER_URL", raising=False)
    try:
        CliRunner().invoke(cli, ["version"])
        assert os.environ.get("OIDC_ISSUER_URL") == "https://idp.example"
    finally:
        os.environ.pop("OIDC_ISSUER_URL", None)


def test_reapply_drops_keys_no_longer_written(home):
    """예전 버전이 쓴 키를 새 버전이 안 쓰면 원래 값으로 되돌린다(ANTHROPIC_DEFAULT_HAIKU_MODEL 회귀)."""
    old = {"env": {"ANTHROPIC_BASE_URL": "https://gw", "ANTHROPIC_DEFAULT_HAIKU_MODEL": "claude-sonnet-5"},
           "apiKeyHelper": "/h", "availableModels": ["opus"]}
    user_settings.write_user_settings(old)
    new = {"env": {"ANTHROPIC_BASE_URL": "https://gw", "ANTHROPIC_SMALL_FAST_MODEL": "claude-sonnet-5"},
           "apiKeyHelper": "/h"}
    user_settings.write_user_settings(new)
    s = _read(home)
    assert "ANTHROPIC_DEFAULT_HAIKU_MODEL" not in s["env"]
    assert "availableModels" not in s
    assert s["env"]["ANTHROPIC_SMALL_FAST_MODEL"] == "claude-sonnet-5"
    user_settings.remove_user_settings()
    assert _read(home) == {}

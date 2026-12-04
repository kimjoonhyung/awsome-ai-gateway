"""build_gateway_settings 의 모델 매핑(env) 검증."""
from cli.managed import build_gateway_settings

_BASE = dict(gateway_url="https://gw", admin_api_url="https://api", api_key_helper_path="api-key-helper")


def test_models_written_to_env():
    env = build_gateway_settings(
        **_BASE,
        models={"model": "claude-opus-5", "opus": "claude-opus-5", "sonnet": "claude-sonnet-5", "haiku": "claude-sonnet-5"},
    )["env"]
    assert env["ANTHROPIC_MODEL"] == "claude-opus-5"
    assert env["ANTHROPIC_DEFAULT_OPUS_MODEL"] == "claude-opus-5"
    assert env["ANTHROPIC_DEFAULT_SONNET_MODEL"] == "claude-sonnet-5"
    assert "ANTHROPIC_DEFAULT_HAIKU_MODEL" not in env  # /model 에 Haiku 항목이 생기지 않게 쓰지 않는다
    assert env["ANTHROPIC_SMALL_FAST_MODEL"] == "claude-sonnet-5"


def test_empty_models_write_nothing():
    env = build_gateway_settings(**_BASE, models={"model": "", "opus": "", "sonnet": "", "haiku": ""})["env"]
    assert not any(k.startswith("ANTHROPIC_DEFAULT_") or k == "ANTHROPIC_MODEL" for k in env)


def test_available_models_top_level():
    doc = build_gateway_settings(**_BASE, available_models=["opus", "sonnet"])
    assert doc["availableModels"] == ["opus", "sonnet"]
    assert "availableModels" not in build_gateway_settings(**_BASE)

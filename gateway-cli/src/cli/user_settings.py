"""Claude Code **사용자 설정**(~/.claude/settings.json)에 게이트웨이 설정을 쓰고 되돌린다.

managed settings(관리자 권한 필요, PC 전체)와 달리 사용자 설정은 권한 없이 쓸 수 있고 Claude Code 가
모든 OS 에서 같은 위치를 읽는다. 설치 스크립트(one-line installer)는 이 방식을 쓴다.

쓰기 전 값은 ~/.gateway-cli/user-settings-state.json 에 남겨 두고, disable 때 그 값으로 정확히 복원한다
(원래 없던 키는 지우고, 덮어쓴 키는 원래 값으로 되돌린다). 다른 설정은 건드리지 않는다.
"""
from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

from cli.utils.config_rw import atomic_write_json, read_json

_MISSING = "__gateway_cli_missing__"


def claude_settings_path() -> Path:
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(base) if base else Path.home() / ".claude") / "settings.json"


def _state_path() -> Path:
    return Path.home() / ".gateway-cli" / "user-settings-state.json"


def is_user_scope_enabled() -> bool:
    return _state_path().exists()


def write_user_settings(doc: dict) -> Path:
    """managed settings 와 같은 형태의 doc({env, apiKeyHelper, statusLine})을 사용자 설정에 병합한다."""
    path = claude_settings_path()
    current = read_json(path) if path.exists() else {}
    state_file = _state_path()
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else None

    if state is None:
        # 첫 적용 — 원래 값을 기록하고 settings.json 자체도 한 번 백업한다.
        env_now = current.get("env") or {}
        state = {
            "env": {k: env_now.get(k, _MISSING) for k in doc.get("env", {})},
            "top": {k: current.get(k, _MISSING) for k in doc if k not in ("env", "_comment")},
        }
        if path.exists():
            shutil.copy2(path, path.with_name(f"settings.json.gateway-backup-{int(time.time())}"))
    else:
        # 재적용 — 이번에 새로 생긴 키만 원래 값을 추가로 기록한다.
        env_now = current.get("env") or {}
        for k in doc.get("env", {}):
            state["env"].setdefault(k, env_now.get(k, _MISSING))
        for k in doc:
            if k not in ("env", "_comment"):
                state["top"].setdefault(k, current.get(k, _MISSING))

    merged = dict(current)
    merged_env = dict(current.get("env") or {})
    # 예전 버전이 썼지만 이번 doc 에는 없는 키(예: ANTHROPIC_DEFAULT_HAIKU_MODEL)는 원래 값으로 되돌린다.
    for k, old in list(state["env"].items()):
        if k not in doc.get("env", {}):
            if old == _MISSING:
                merged_env.pop(k, None)
            else:
                merged_env[k] = old
            del state["env"][k]
    for k, old in list(state["top"].items()):
        if k not in doc:
            if old == _MISSING:
                merged.pop(k, None)
            else:
                merged[k] = old
            del state["top"][k]
    merged_env.update(doc.get("env", {}))
    merged["env"] = merged_env
    for k, v in doc.items():
        if k not in ("env", "_comment"):
            merged[k] = v

    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(path, merged)
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def remove_user_settings() -> Path | None:
    """write_user_settings 이전 상태로 되돌린다. 적용한 적이 없으면 None."""
    state_file = _state_path()
    if not state_file.exists():
        return None
    state = json.loads(state_file.read_text(encoding="utf-8"))
    path = claude_settings_path()
    current = read_json(path) if path.exists() else {}

    env = dict(current.get("env") or {})
    for k, old in state.get("env", {}).items():
        if old == _MISSING:
            env.pop(k, None)
        else:
            env[k] = old
    if env:
        current["env"] = env
    else:
        current.pop("env", None)
    for k, old in state.get("top", {}).items():
        if old == _MISSING:
            current.pop(k, None)
        else:
            current[k] = old

    atomic_write_json(path, current)
    state_file.unlink()
    return path

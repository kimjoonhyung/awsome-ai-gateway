#!/usr/bin/env python3
"""BI 챗 도구 Lambda(query_db, get_schema) 패키지를 만든다.

terraform 이 deployment/terraform/modules/agentcore-runtime/build/{query_db,get_schema}
디렉터리를 zip 으로 묶어 배포하므로, enable_chat_db_tools=true 인 환경은
terraform plan 전에 이 스크립트를 한 번 실행해야 한다.

사용법 (리포 루트에서):
    macOS / Linux : python3 admin-chat-agent/lambdas/build_lambdas.py
    Windows       : py admin-chat-agent\\lambdas\\build_lambdas.py

어느 OS 에서 실행하든 Lambda 런타임(Linux x86_64, Python 3.12)용 wheel 을 받는다.
build-lambdas.sh 와 같은 결과를 만든다(macOS/Linux 에서는 그것을 써도 된다).
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
BUILD_DIR = REPO_ROOT / "deployment" / "terraform" / "modules" / "agentcore-runtime" / "build"
WHITELIST = REPO_ROOT / "admin-chat-agent" / "config" / "schema_whitelist.yaml"
PY_VERSION = "3.12"
PLATFORM = "manylinux2014_x86_64"


def build_one(name: str) -> None:
    src = HERE / name
    out = BUILD_DIR / name
    print(f">>> {name} -> {out}")
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)

    for f in src.glob("*.py"):
        shutil.copy2(f, out / f.name)
    shutil.copy2(WHITELIST, out / "schema_whitelist.yaml")

    req = src / "requirements.txt"
    if req.exists() and req.stat().st_size > 0:
        subprocess.run(
            [
                sys.executable, "-m", "pip", "install",
                "--platform", PLATFORM,
                "--python-version", PY_VERSION,
                "--implementation", "cp",
                "--only-binary=:all:",
                "--target", str(out),
                "--upgrade", "--quiet",
                "--disable-pip-version-check",
                "-r", str(req),
            ],
            check=True,
        )

    for pattern in ("__pycache__", "*.dist-info"):
        for d in out.rglob(pattern):
            if d.is_dir():
                shutil.rmtree(d, ignore_errors=True)
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) / 1024 / 1024
    print(f"    완료 — {size:.1f} MB")


def main() -> None:
    if not WHITELIST.exists():
        sys.exit(f"❌ schema_whitelist.yaml 이 없습니다: {WHITELIST}")
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    build_one("query_db")
    build_one("get_schema")
    print("\n✅ Lambda 패키지 준비 완료. 이제 terraform plan 을 실행하세요.")


if __name__ == "__main__":
    main()

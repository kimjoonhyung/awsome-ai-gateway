#!/usr/bin/env python3
"""컨테이너 이미지를 AWS CodeBuild 에서 빌드해 ECR 에 올린다 (로컬 Docker 불필요).

사용법 (리포 루트에서):
    macOS / Linux : python3 deployment/scripts/build_images.py
    Windows       : py deployment\\scripts\\build_images.py

옵션:
    --env prod            terraform 환경 이름 (기본 prod)
    --tag 20261202-1530   이미지 태그 (기본: 현재 시각 YYYYMMDD-HHMM)
    --only gateway-proxy  일부 이미지만 다시 빌드 (여러 번 지정 가능)
    --no-chat-agent       admin-chat-agent(arm64) 빌드를 건너뜀

필요한 것: Python 3.9+, AWS CLI v2 (자격증명 설정 완료), terraform apply 로 만든
ECR 리포지토리와 CodeBuild 프로젝트(deployment/terraform/environments/llm-gateway-<env>/build.tf).

끝나면 태그를 deployment/.image-tag 에 기록한다. install-eks.sh 가 이 값을 읽는다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROJECT = "llm-gateway"
SERVICES = [
    "gateway-proxy",
    "admin-api",
    "admin-ui",
    "notification-worker",
    "cost-recorder-worker",
    "migration",
]
CHAT_AGENT = "admin-chat-agent"

# 빌드에 필요 없는 것 — zip 크기를 줄이고 비밀이 올라가지 않게 한다.
EXCLUDE_DIRS = {
    ".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", ".terraform", ".next", "dist", "build",
    "legacy", "video",
}
EXCLUDE_SUFFIXES = (".tfstate", ".tfstate.backup", ".tfplan", ".pyc")
EXCLUDE_NAMES = {"terraform.tfvars", ".env", "tf.plan", ".image-tag"}


def aws(*args: str) -> dict:
    """AWS CLI 를 호출하고 JSON 결과를 돌려준다."""
    exe = shutil.which("aws")
    if not exe:
        sys.exit("❌ AWS CLI 를 찾을 수 없습니다. 가이드의 '도구 설치' 단계를 먼저 하세요.")
    out = subprocess.run(
        [exe, *args, "--output", "json"], capture_output=True, text=True, encoding="utf-8"
    )
    if out.returncode != 0:
        sys.exit(f"❌ aws {' '.join(args[:2])} 실패:\n{out.stderr.strip()}")
    return json.loads(out.stdout) if out.stdout.strip() else {}


def make_zip(dest: Path) -> int:
    count = 0
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(REPO_ROOT):
            dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
            for name in files:
                if name in EXCLUDE_NAMES or name.endswith(EXCLUDE_SUFFIXES):
                    continue
                path = Path(root) / name
                arc = path.relative_to(REPO_ROOT).as_posix()
                info = zipfile.ZipInfo.from_file(path, arc)
                # 쉘 스크립트 실행 권한 유지 (Windows 에서 묶어도 Linux 에서 실행되도록)
                if name.endswith(".sh"):
                    info.external_attr = (0o100755 << 16)
                with open(path, "rb") as fh:
                    zf.writestr(info, fh.read(), zipfile.ZIP_DEFLATED)
                count += 1
    return count


def start_build(project: str, tag: str, services: list[str], extra: dict[str, str]) -> str:
    env = [
        {"name": "IMAGE_TAG", "value": tag, "type": "PLAINTEXT"},
        {"name": "SERVICES", "value": " ".join(services), "type": "PLAINTEXT"},
    ] + [{"name": k, "value": v, "type": "PLAINTEXT"} for k, v in extra.items()]
    res = aws(
        "codebuild", "start-build",
        "--project-name", project,
        "--environment-variables-override", json.dumps(env),
    )
    return res["build"]["id"]


def wait(builds: dict[str, str], region: str) -> bool:
    """빌드가 모두 끝날 때까지 기다린다. 모두 성공하면 True."""
    last: dict[str, str] = {}
    while True:
        res = aws("codebuild", "batch-get-builds", "--ids", *builds.values())
        done = True
        for b in res["builds"]:
            label = next(k for k, v in builds.items() if v == b["id"])
            state = f'{b["buildStatus"]} / {b.get("currentPhase", "")}'
            if last.get(label) != state:
                ts = dt.datetime.now().strftime("%H:%M:%S")
                print(f"  [{ts}] {label:6s} {state}")
                last[label] = state
            if b["buildStatus"] == "IN_PROGRESS":
                done = False
        if done:
            break
        time.sleep(20)

    ok = True
    for b in res["builds"]:
        label = next(k for k, v in builds.items() if v == b["id"])
        if b["buildStatus"] != "SUCCEEDED":
            ok = False
            logs = b.get("logs", {})
            print(f"\n❌ {label} 빌드 실패 ({b['buildStatus']}). 로그 보기:")
            print(f"   aws logs tail {logs.get('groupName')} --log-stream-names "
                  f"{logs.get('streamName')} --region {region}")
            if logs.get("deepLink"):
                print(f"   콘솔: {logs['deepLink']}")
    return ok


def main() -> None:
    # 파이프/파일로 출력해도 진행 상황이 바로 보이게
    sys.stdout.reconfigure(line_buffering=True)
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--env", default="prod")
    p.add_argument("--tag", default=dt.datetime.now().strftime("%Y%m%d-%H%M"))
    p.add_argument("--only", action="append", choices=SERVICES + [CHAT_AGENT])
    p.add_argument("--no-chat-agent", action="store_true")
    a = p.parse_args()

    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "ap-northeast-2"
    os.environ["AWS_REGION"] = region
    account = aws("sts", "get-caller-identity")["Account"]
    prefix = f"{PROJECT}-{a.env}-image-build"
    bucket = f"{prefix}-src-{account}"

    wanted = a.only or SERVICES + ([] if a.no_chat_agent else [CHAT_AGENT])
    amd64 = [s for s in wanted if s in SERVICES]
    arm64 = [s for s in wanted if s == CHAT_AGENT]

    print(f"계정 {account} / 리전 {region} / 태그 {a.tag}")
    print(f"  amd64: {' '.join(amd64) or '-'}")
    print(f"  arm64: {' '.join(arm64) or '-'}")

    with tempfile.TemporaryDirectory() as tmp:
        z = Path(tmp) / "source.zip"
        n = make_zip(z)
        size = z.stat().st_size / 1024 / 1024
        print(f"\n1) 소스 압축: 파일 {n}개, {size:.1f} MB")
        aws("s3", "cp", str(z), f"s3://{bucket}/source.zip", "--only-show-errors")
        print(f"   업로드 완료: s3://{bucket}/source.zip")

    print("\n2) CodeBuild 시작")
    builds: dict[str, str] = {}
    if amd64:
        builds["amd64"] = start_build(f"{prefix}-amd64", a.tag, amd64, {})
    if arm64:
        builds["arm64"] = start_build(
            f"{prefix}-arm64", a.tag, arm64,
            {"CHAT_AGENT_REPO": f"{PROJECT}-{a.env}-admin-chat-agent"},
        )
    for k, v in builds.items():
        print(f"   {k}: {v}")

    print("\n3) 빌드 진행 상황 (보통 5~10분)")
    if not wait(builds, region):
        sys.exit(1)

    (REPO_ROOT / "deployment" / ".image-tag").write_text(a.tag + "\n", encoding="utf-8")
    print(f"\n✅ 완료. 이미지 태그 {a.tag} 를 deployment/.image-tag 에 기록했습니다.")


if __name__ == "__main__":
    main()

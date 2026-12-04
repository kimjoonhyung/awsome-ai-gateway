#!/usr/bin/env python3
"""BI 챗 에이전트(admin-chat-agent)를 Bedrock AgentCore Runtime 에 배포한다.

하는 일:
  1) terraform output 에서 ECR / 실행 role / S3 staging / Lambda 이름을 읽는다.
  2) Code Interpreter(<runtime>_interp)가 없으면 만든다. (에이전트의 코드 실행·리포트 작성용)
  3) AgentCore Runtime 을 만들거나(없을 때) 새 이미지·환경변수로 갱신한다.
  4) READY 가 될 때까지 기다린 뒤 Runtime ARN 을 출력한다.
     install-eks.sh 는 같은 이름으로 Runtime 을 찾아 admin-api 에 ARN 을 넣는다.

사용법 (리포 루트에서, build_images.py 로 admin-chat-agent 이미지를 올린 뒤):
    macOS / Linux : python3 deployment/scripts/deploy_chat_agent.py
    Windows       : py deployment\\scripts\\deploy_chat_agent.py

옵션:
    --env prod             terraform 환경 이름 (기본 prod)
    --tag 20261202-1530    이미지 태그 (기본: deployment/.image-tag)
    --model <model id>     에이전트가 쓸 Bedrock 모델 (기본 anthropic.claude-opus-5)

필요한 것: Python 3.9+, AWS CLI v2, terraform (apply 완료된 상태)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def run(cmd: list[str], *, cwd: Path | None = None) -> str:
    exe = shutil.which(cmd[0])
    if not exe:
        sys.exit(f"❌ '{cmd[0]}' 을(를) 찾을 수 없습니다. 가이드의 '도구 설치' 단계를 먼저 하세요.")
    out = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, encoding="utf-8", cwd=cwd)
    if out.returncode != 0:
        sys.exit(f"❌ {' '.join(cmd[:3])} 실패:\n{out.stderr.strip()}")
    return out.stdout


def aws(*args: str) -> dict:
    out = run(["aws", *args, "--output", "json"])
    return json.loads(out) if out.strip() else {}


def tf_outputs(env: str) -> dict:
    tf_dir = REPO_ROOT / "deployment" / "terraform" / "environments" / f"llm-gateway-{env}"
    raw = json.loads(run(["terraform", "output", "-json"], cwd=tf_dir))
    return {k: v.get("value") for k, v in raw.items()}


def wait_status(get, ok: str, label: str, timeout: int = 900) -> dict:
    start = time.time()
    last = None
    while True:
        res = get()
        status = res.get("status")
        if status != last:
            print(f"   {label}: {status}")
            last = status
        if status == ok:
            return res
        if status and status.endswith("FAILED"):
            sys.exit(f"❌ {label} 실패: {res.get('failureReason') or res}")
        if time.time() - start > timeout:
            sys.exit(f"❌ {label} 가 {timeout}s 안에 {ok} 가 되지 않았습니다.")
        time.sleep(10)


def ensure_code_interpreter(name: str, role_arn: str) -> str:
    items = aws("bedrock-agentcore-control", "list-code-interpreters").get("codeInterpreterSummaries", [])
    found = next((i for i in items if i.get("name") == name), None)
    if found:
        cid = found["codeInterpreterId"]
        print(f"   이미 있음: {cid}")
    else:
        res = aws(
            "bedrock-agentcore-control", "create-code-interpreter",
            "--name", name,
            "--execution-role-arn", role_arn,
            "--network-configuration", json.dumps({"networkMode": "PUBLIC"}),
            "--description", "admin-chat-agent code/report specialist",
        )
        cid = res["codeInterpreterId"]
        print(f"   생성: {cid}")
    wait_status(
        lambda: aws("bedrock-agentcore-control", "get-code-interpreter", "--code-interpreter-id", cid),
        "READY", "Code Interpreter",
    )
    return cid


def main() -> None:
    sys.stdout.reconfigure(line_buffering=True)
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--env", default="prod")
    p.add_argument("--tag")
    p.add_argument("--model", default="anthropic.claude-opus-5")
    a = p.parse_args()

    region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or "ap-northeast-2"
    os.environ["AWS_REGION"] = region

    tag = a.tag
    if not tag:
        tag_file = REPO_ROOT / "deployment" / ".image-tag"
        if not tag_file.exists():
            sys.exit("❌ deployment/.image-tag 가 없습니다. build_images.py 를 먼저 실행하거나 --tag 를 주세요.")
        tag = tag_file.read_text(encoding="utf-8").strip()

    print("1) terraform output 읽기")
    o = tf_outputs(a.env)
    need = ["chat_agent_ecr_url", "chat_agent_execution_role_arn", "chat_agent_staging_bucket", "chat_agent_runtime_name"]
    missing = [k for k in need if not o.get(k)]
    if missing:
        sys.exit(f"❌ terraform output 누락: {missing}. enable_chat_agent=true 로 apply 했는지 확인하세요.")
    name = o["chat_agent_runtime_name"]
    role = o["chat_agent_execution_role_arn"]
    image = f"{o['chat_agent_ecr_url']}:{tag}"
    print(f"   runtime : {name}\n   image   : {image}\n   model   : {a.model}")

    print("\n2) Code Interpreter")
    cid = ensure_code_interpreter(f"{name}_interp", role)

    env = {
        "AWS_REGION": region,
        "MODEL_OPUS": a.model,
        "CHAT_STAGING_BUCKET": o["chat_agent_staging_bucket"],
        "CODE_INTERPRETER_ID": cid,
    }
    if o.get("chat_agent_query_db_function"):
        env["LAMBDA_QUERY_DB"] = o["chat_agent_query_db_function"]
    if o.get("chat_agent_get_schema_function"):
        env["LAMBDA_GET_SCHEMA"] = o["chat_agent_get_schema_function"]

    common = [
        "--agent-runtime-artifact", json.dumps({"containerConfiguration": {"containerUri": image}}),
        "--role-arn", role,
        "--network-configuration", json.dumps({"networkMode": "PUBLIC"}),
        "--protocol-configuration", json.dumps({"serverProtocol": "HTTP"}),
        # update 는 기존 환경변수를 유지하지 않는다 — 항상 전체 집합을 보낸다.
        "--environment-variables", json.dumps(env),
    ]

    print("\n3) AgentCore Runtime")
    runtimes = aws("bedrock-agentcore-control", "list-agent-runtimes").get("agentRuntimes", [])
    found = next((r for r in runtimes if r.get("agentRuntimeName") == name), None)
    if found:
        rid = found["agentRuntimeId"]
        aws("bedrock-agentcore-control", "update-agent-runtime", "--agent-runtime-id", rid, *common)
        print(f"   갱신: {rid}")
    else:
        # 인바운드 인증은 IAM(SigV4) — admin-api 가 IRSA 로 호출한다. JWT authorizer 를 붙이면 안 된다.
        res = aws("bedrock-agentcore-control", "create-agent-runtime", "--agent-runtime-name", name, *common)
        rid = res["agentRuntimeId"]
        print(f"   생성: {rid}")

    res = wait_status(
        lambda: aws("bedrock-agentcore-control", "get-agent-runtime", "--agent-runtime-id", rid),
        "READY", "Runtime",
    )
    print(f"\n✅ 완료\n   AGENTCORE_RUNTIME_ARN={res['agentRuntimeArn']}")
    print("   다음: install-eks.sh 를 다시 실행하면 admin-api 에 이 ARN 이 들어갑니다.")


if __name__ == "__main__":
    main()

# ==============================================================================
# BI 챗 에이전트(admin-chat-agent) — admin-api 쪽 권한과 install 스크립트용 output
# ==============================================================================
# admin-api 는 IRSA 자격증명으로 AgentCore Runtime 을 SigV4 호출하고, 인라인 SQL 재실행을
# 위해 query_db Lambda 를 부르며, 에이전트가 만든 리포트(S3, KMS 암호화)를 presigned URL 로
# 내려준다. irsa 모듈의 admin-api 정책에는 이 권한이 없어서 여기서 붙인다.
#
# Runtime 자체(CreateAgentRuntime)와 Code Interpreter 는 terraform 이 아니라
# deployment/scripts/deploy_chat_agent.py 가 만든다(이미지 push 이후 단계라서).
# ==============================================================================

locals {
  admin_api_role_name = element(split("/", module.irsa.admin_api_role_arn), length(split("/", module.irsa.admin_api_role_arn)) - 1)
  # AgentCore Runtime 이름은 하이픈을 허용하지 않는다.
  chat_agent_runtime_name = replace("${var.project}-${var.environment}-admin-chat-agent", "-", "_")
}

resource "aws_iam_role_policy" "admin_api_chat_agent" {
  count = var.enable_chat_agent ? 1 : 0
  name  = "chat-agent"
  role  = local.admin_api_role_name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [
        {
          Sid    = "InvokeChatAgentRuntime"
          Effect = "Allow"
          Action = ["bedrock-agentcore:InvokeAgentRuntime"]
          Resource = [
            "arn:aws:bedrock-agentcore:${var.aws_region}:${data.aws_caller_identity.current.account_id}:runtime/${local.chat_agent_runtime_name}-*",
            "arn:aws:bedrock-agentcore:${var.aws_region}:${data.aws_caller_identity.current.account_id}:runtime/${local.chat_agent_runtime_name}-*/runtime-endpoint/*",
          ]
        },
        {
          Sid      = "ReadChatReports"
          Effect   = "Allow"
          Action   = ["s3:GetObject"]
          Resource = "${module.agentcore_runtime[0].staging_bucket_arn}/reports/*"
        },
        {
          Sid      = "DecryptChatStaging"
          Effect   = "Allow"
          Action   = ["kms:Decrypt"]
          Resource = module.agentcore_runtime[0].kms_key_arn
        },
      ],
      var.enable_chat_db_tools ? [{
        Sid      = "InvokeQueryDb"
        Effect   = "Allow"
        Action   = ["lambda:InvokeFunction"]
        Resource = "arn:aws:lambda:${var.aws_region}:${data.aws_caller_identity.current.account_id}:function:${module.agentcore_runtime[0].query_db_function_name}"
      }] : [],
    )
  })
}

output "chat_agent_runtime_name" {
  value = var.enable_chat_agent ? local.chat_agent_runtime_name : null
}
output "chat_agent_query_db_function" {
  value = try(module.agentcore_runtime[0].query_db_function_name, null)
}
output "chat_agent_get_schema_function" {
  value = try(module.agentcore_runtime[0].get_schema_function_name, null)
}
output "chat_agent_reader_secret_arn" {
  value = try(module.agentcore_runtime[0].chat_reader_secret_arn, null)
}

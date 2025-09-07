# 配置文件：用户需在此处填写阿里云百炼（DashScope）的 API Key
# 将下方字符串替换为你的真实 API Key，例如："sk-xxxxxxxxxxxxxxxx"
DASHSCOPE_API_KEY = "sk-0a572210d4be4326b1391d424eb226cf"
# 可选：指定使用的模型名称（默认 qwen-turbo），例如："qwen-turbo"、"qwen-plus"、"qwen-max"
DASHSCOPE_MODEL = "qwen-turbo"

# ---------------- 可选：NVIDIA NIM(OpenAI 兼容) 提供方配置 ----------------
# 说明：若希望走 NVIDIA 技术栈，只需：
# 1) 将 PROVIDER 设为 "nvidia" 或 "nim" 或 "triton"
# 2) NIM：配置 NIM_API_BASE 与 NIM_API_KEY（示例：NIM_API_BASE="https://your-nim-endpoint/v1"）
#    TRITON：配置 TRITON_URL 与 TRITON_MODEL_NAME（示例：TRITON_URL="localhost:8000"）
# 3) 模型名：NIM_MODEL 或 TRITON_MODEL_NAME
# 若未配置，则系统仍默认使用阿里云百炼 DashScope。
PROVIDER = "dashscope"  # 可改为 "nvidia"/"nim"/"triton"

# NIM 配置
NIM_API_BASE = ""
NIM_API_KEY = "YOUR_NIM_API_KEY"
NIM_MODEL = "nvidia-nim"  # 例如：meta/llama-3.1-8b-instruct

# Triton 配置（占位：连通性验证与占位回复）
TRITON_URL = ""            # 例如：localhost:8000
TRITON_MODEL_NAME = ""      # 例如：your_triton_model

# Guardrails 说明：若本机安装了 nemoguardrails，将自动提示启用基础脱敏；未安装则不生效。
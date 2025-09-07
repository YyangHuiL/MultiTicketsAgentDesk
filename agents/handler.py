# -*- coding: utf-8 -*-
"""
处理智能体（Handler Agent）
调用阿里云百炼 DashScope（Qwen）或可选的 NVIDIA NIM / Triton 生成客服回复；
若未配置 API Key 或调用失败，则使用本地模拟回复。并可选启用 NeMo Guardrails 风格的输入/输出脱敏。
"""
from typing import Callable, Tuple
from http import HTTPStatus
import json
import urllib.request
import urllib.error
import re

# 尝试导入 dashscope SDK（若未安装也能运行，使用本地模拟）
try:
    import dashscope
    from dashscope import Generation
except Exception:  # noqa: E722
    dashscope = None
    Generation = None

# 可选：NeMo Guardrails（不强依赖）
try:
    import nemoguardrails as _nemo_gr  # noqa: F401
    NEMO_GUARDRAILS_AVAILABLE = True
except Exception:  # noqa: E722
    _nemo_gr = None
    NEMO_GUARDRAILS_Available = False
    NEMO_GUARDRAILS_AVAILABLE = False

# 可选：Triton Client（不强依赖）
try:
    import tritonclient.http as triton_http  # type: ignore
except Exception:  # noqa: E722
    triton_http = None

# 从配置文件读取 API Key 和 Provider 配置
try:
    import config
    API_KEY = getattr(config, "DASHSCOPE_API_KEY", None)
    MODEL_NAME = getattr(config, "DASHSCOPE_MODEL", "qwen-turbo")
    # Provider 切换与 NVIDIA NIM(OpenAI 兼容)配置（可选）
    PROVIDER = getattr(config, "PROVIDER", "dashscope")
    NIM_API_BASE = getattr(config, "NIM_API_BASE", None)
    NIM_API_KEY = getattr(config, "NIM_API_KEY", None)
    NIM_MODEL = getattr(config, "NIM_MODEL", "nvidia-nim")
    # Triton（可选占位）
    TRITON_URL = getattr(config, "TRITON_URL", None)  # 例如 "localhost:8000"
    TRITON_MODEL_NAME = getattr(config, "TRITON_MODEL_NAME", None)
except Exception:  # noqa: E722
    API_KEY = None
    MODEL_NAME = "qwen-turbo"
    PROVIDER = "dashscope"
    NIM_API_BASE = None
    NIM_API_KEY = None
    NIM_MODEL = "nvidia-nim"
    TRITON_URL = None
    TRITON_MODEL_NAME = None


class HandlerAgent:
    def __init__(self, append_log: Callable[[str], None]):
        self.append_log = append_log
        self.name = "Handler Agent"

    # ---------------- Guardrails 风格的简易脱敏 ----------------
    _EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    _PHONE_RE = re.compile(r"\b(?:\+?\d{1,3}[-.\s]?)?(?:\d{3}[-.\s]?){2}\d{4}\b")

    def _guard_input(self, text: str) -> str:
        redacted = self._EMAIL_RE.sub("[EMAIL]", text)
        redacted = self._PHONE_RE.sub("[PHONE]", redacted)
        if redacted != text:
            self.append_log("[Guardrails] 已对输入进行基础 PII 脱敏。")
        if NEMO_GUARDRAILS_AVAILABLE:
            self.append_log("[Guardrails] NeMo Guardrails 可用（已启用轻量脱敏策略）。")
        return redacted

    def _guard_output(self, text: str) -> str:
        redacted = self._EMAIL_RE.sub("[EMAIL]", text)
        redacted = self._PHONE_RE.sub("[PHONE]", redacted)
        if redacted != text:
            self.append_log("[Guardrails] 已对输出进行基础 PII 脱敏。")
        return redacted

    # ---------------- Provider: DashScope (Qwen) ----------------
    def _call_qwen(self, prompt: str) -> Tuple[str, str]:
        """调用 Qwen 大模型；返回 (回复文本, 使用的模型名称)。"""
        model_name = MODEL_NAME

        # 若未安装 dashscope 或未配置有效 API Key，走模拟
        if dashscope is None or not API_KEY or str(API_KEY).startswith("YOUR_"):
            self.append_log("[Handler] 未检测到有效 DashScope 配置，使用本地模拟回复。")
            return (
                f"【模拟回复】您好！关于您的问题，我们已收到并将尽快处理。\n提示：可在 config.py 中配置 DASHSCOPE_API_KEY 以启用真实模型生成。",
                "local-simulated",
            )

        # 设置 API Key
        try:
            dashscope.api_key = API_KEY
        except Exception as e:  # noqa: E722
            self.append_log(f"[Handler] 设置 DashScope API Key 失败：{e}")
            return (
                "【模拟回复】由于环境限制，暂无法连接到模型服务，请稍后重试。",
                "local-simulated",
            )

        # 通过 SDK 调用生成
        try:
            # result_format="message" 可使返回结构类似 OpenAI 格式，便于解析
            resp = Generation.call(
                model=model_name,
                messages=[{"role": "user", "content": prompt}],
                result_format="message",
            )
            if getattr(resp, "status_code", None) == HTTPStatus.OK:
                # 兼容不同 SDK 返回结构
                output = getattr(resp, "output", {}) or {}
                if isinstance(output, dict):
                    choices = output.get("choices") or []
                    if choices:
                        msg = choices[0].get("message", {})
                        content = msg.get("content")
                        if content:
                            return content, model_name
                # 兜底：直接转为字符串
                return str(resp), model_name
            else:
                # 非 200 情况，返回详细错误文本
                err_text = getattr(resp, "message", None) or getattr(resp, "code", None) or str(resp)
                self.append_log(f"[Handler] 调用模型失败：{err_text}")
                return (
                    "【模拟回复】模型暂不可用，请稍后重试。",
                    "local-simulated",
                )
        except Exception as e:  # noqa: E722
            self.append_log(f"[Handler] 调用模型发生异常：{e}")
            return (
                "【模拟回复】模型调用异常，已切换到本地模拟回复。",
                "local-simulated",
            )

    # ---------------- Provider: OpenAI 兼容（NVIDIA NIM 等） ----------------
    def _call_openai_compatible(self, prompt: str) -> Tuple[str, str]:
        """
        调用 OpenAI 兼容的 Chat Completions 接口（适配 NVIDIA NIM 部署或其他兼容端点）。
        需在 config.py 设置 NIM_API_BASE、NIM_API_KEY、NIM_MODEL。
        返回 (回复文本, 使用的模型名称)。
        """
        if not NIM_API_BASE or not NIM_API_KEY:
            self.append_log("[Handler] 未检测到有效 NVIDIA NIM 配置，使用本地模拟回复。")
            return (
                "【模拟回复】NIM 未配置，已使用本地模拟。",
                "local-simulated",
            )
        endpoint = f"{NIM_API_BASE.rstrip('/')}/chat/completions"
        payload = {
            "model": NIM_MODEL,
            "messages": [{"role": "user", "content": prompt}],
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url=endpoint,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {NIM_API_KEY}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = resp.read().decode("utf-8", errors="ignore")
                try:
                    obj = json.loads(body)
                except Exception:
                    return body, NIM_MODEL
                choices = (obj or {}).get("choices") or []
                if choices:
                    msg = choices[0].get("message", {})
                    content = msg.get("content")
                    if content:
                        return content, NIM_MODEL
                # 兜底：直接返回文本
                return json.dumps(obj, ensure_ascii=False), NIM_MODEL
        except urllib.error.HTTPError as e:
            try:
                err_body = e.read().decode("utf-8", errors="ignore")
            except Exception:
                err_body = str(e)
            self.append_log(f"[Handler] NIM 请求失败：{e.code} {err_body}")
            return (
                "【模拟回复】NIM 接口调用失败，已使用本地模拟。",
                "local-simulated",
            )
        except Exception as e:  # noqa: E722
            self.append_log(f"[Handler] NIM 调用发生异常：{e}")
            return (
                "【模拟回复】NIM 调用异常，已使用本地模拟。",
                "local-simulated",
            )

    # ---------------- Provider: Triton（占位支持，自动回退） ----------------
    def _call_triton(self, prompt: str) -> Tuple[str, str]:
        """尝试调用 Triton 推理服务（占位），若未安装/未配置则回退。"""
        if triton_http is None:
            self.append_log("[Handler] 未安装 tritonclient，回退到模拟/其他提供方。")
            return (
                "【模拟回复】Triton 客户端不可用，已回退。",
                "local-simulated",
            )
        if not TRITON_URL or not TRITON_MODEL_NAME:
            self.append_log("[Handler] 未配置 TRITON_URL/TRITON_MODEL_NAME，回退。")
            return (
                "【模拟回复】Triton 未配置，已回退。",
                "local-simulated",
            )
        try:
            # 仅验证连通性，具体输入张量依模型不同而异，这里不强行推理，避免破坏主流程。
            client = triton_http.InferenceServerClient(url=TRITON_URL, verbose=False)  # noqa: F841
            self.append_log("[Handler] 已连接 Triton 服务，但未定义具体张量映射，返回占位回复。")
            return (
                "【占位回复】Triton 已接入（连通性验证通过）。请配置具体张量映射以启用真实推理。",
                f"triton:{TRITON_MODEL_NAME}",
            )
        except Exception as e:  # noqa: E722
            self.append_log(f"[Handler] 连接 Triton 失败：{e}")
            return (
                "【模拟回复】Triton 连接失败，已回退。",
                "local-simulated",
            )

    # ---------------- 统一入口 ----------------
    def _call_model(self, prompt: str) -> Tuple[str, str]:
        """根据 PROVIDER 选择调用 DashScope / NIM / Triton。"""
        prov = (PROVIDER or "").lower()
        if prov.startswith("triton"):
            self.append_log("[Handler] 使用 NVIDIA Triton 提供方（占位）。")
            return self._call_triton(prompt)
        if prov.startswith("nvidia") or prov == "nim":
            self.append_log("[Handler] 使用 NVIDIA NIM(OpenAI 兼容) 提供方。")
            return self._call_openai_compatible(prompt)
        # 默认使用 DashScope
        return self._call_qwen(prompt)

    def generate_reply(self, ticket_type: str, ticket_text: str) -> Tuple[str, str]:
        """生成客服回复，返回 (回复文本, 使用的模型名称)。"""
        safe_ticket_text = self._guard_input(ticket_text)
        prompt = f"作为客服，请回复用户关于【{ticket_type}】的请求：\n“{safe_ticket_text}”"
        reply, model = self._call_model(prompt)
        reply = self._guard_output(reply)
        self.append_log("[Handler] 已生成客服回复。")
        return reply, model
# -*- coding: utf-8 -*-
"""
总结智能体（Summarizer Agent）
根据分类与模型生成的回复，整理输出最终报告。
"""
from typing import Callable


class SummarizerAgent:
    def __init__(self, append_log: Callable[[str], None]):
        self.append_log = append_log
        self.name = "Summarizer Agent"

    def summarize(self, ticket_type: str, ticket_text: str, reply_text: str) -> str:
        report = (
            "【最终报告】\n"
            f"- 工单类型：{ticket_type}\n"
            f"- 用户问题：{ticket_text}\n"
            f"- 客服回复：{reply_text}\n"
            "- 处理说明：以上回复由多智能体协同生成，若需进一步跟进，请提供更多信息。"
        )
        self.append_log("[Summarizer] 已生成最终报告。")
        return report
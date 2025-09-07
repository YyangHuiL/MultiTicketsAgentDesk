# -*- coding: utf-8 -*-
"""
调度智能体（Scheduler Agent）
负责接收用户工单，编排调用：分类 -> 处理 -> 总结
所有智能体之间的通信以 MCP 消息形式记录到日志。
"""
from typing import Callable, Dict, Optional
from utils.mcp import build_mcp_message, log_mcp
from agents.classifier import ClassifierAgent
from agents.handler import HandlerAgent
from agents.summarizer import SummarizerAgent
import time
import uuid


class SchedulerAgent:
    def __init__(self, append_log: Callable[[str], None], on_stage: Optional[Callable[[str], None]] = None, on_agent: Optional[Callable[[str, str], None]] = None):
        self.append_log = append_log
        self.on_stage = on_stage
        self.on_agent = on_agent
        self.name = "Scheduler Agent"
        # 为该次流水线生成全局 trace_id
        self.trace_id = str(uuid.uuid4())

    def _set_stage(self, stage: str):
        if self.on_stage:
            try:
                self.on_stage(stage)
            except Exception:
                pass

    def _set_agent(self, agent: str, status: str):
        if self.on_agent:
            try:
                self.on_agent(agent, status)
            except Exception:
                pass

    def run(self, ticket_text: str) -> Dict[str, str]:
        """执行完整流程，返回分类结果、模型回复与最终报告。"""
        self.append_log("[INFO] 调度开始，已接收用户工单内容。")

        # 1) 调用分类智能体
        self._set_stage("分类中")
        self._set_agent("Classifier", "in_progress")
        classifier = ClassifierAgent(self.append_log)
        span_classify_req = str(uuid.uuid4())
        t0 = time.time()
        msg_to_classifier = build_mcp_message(
            sender=self.name,
            receiver="Classifier Agent",
            action="classify",
            content={"ticket": ticket_text},
            trace_id=self.trace_id,
            span_id=span_classify_req,
            parent_id=None,
            stage="classify",
            severity="info",
            meta={"hint": "request"},
        )
        log_mcp(self.append_log, msg_to_classifier)
        ticket_type = classifier.classify(ticket_text)
        latency_ms = int((time.time() - t0) * 1000)
        msg_from_classifier = build_mcp_message(
            sender="Classifier Agent",
            receiver=self.name,
            action="classification_result",
            content={"type": ticket_type},
            trace_id=self.trace_id,
            span_id=str(uuid.uuid4()),
            parent_id=span_classify_req,
            stage="classify",
            severity="info",
            meta={"latency_ms": latency_ms},
        )
        log_mcp(self.append_log, msg_from_classifier)
        self._set_agent("Classifier", "done")

        # 2) 调用处理智能体（调用大模型）
        self._set_stage("生成回复中")
        self._set_agent("Handler", "in_progress")
        handler = HandlerAgent(self.append_log)
        span_handle_req = str(uuid.uuid4())
        t0 = time.time()
        msg_to_handler = build_mcp_message(
            sender=self.name,
            receiver="Handler Agent",
            action="handle",
            content={"type": ticket_type, "ticket": ticket_text},
            trace_id=self.trace_id,
            span_id=span_handle_req,
            parent_id=None,
            stage="handle",
            severity="info",
            meta={"hint": "request"},
        )
        log_mcp(self.append_log, msg_to_handler)
        reply_text, used_model = handler.generate_reply(ticket_type, ticket_text)
        latency_ms = int((time.time() - t0) * 1000)
        # 推断 provider（从模型名或前缀猜测）
        provider = "dashscope"
        if used_model and isinstance(used_model, str):
            if used_model.startswith("triton:"):
                provider = "triton"
            elif used_model.lower() == "local-simulated":
                provider = "local"
            elif any(k in used_model.lower() for k in ["nim", "llama", "nvidia"]):
                provider = "nim"
        msg_from_handler = build_mcp_message(
            sender="Handler Agent",
            receiver=self.name,
            action="handle_result",
            content={"reply": reply_text, "model": used_model},
            trace_id=self.trace_id,
            span_id=str(uuid.uuid4()),
            parent_id=span_handle_req,
            stage="handle",
            severity="info",
            meta={"latency_ms": latency_ms, "provider": provider, "model": used_model},
        )
        log_mcp(self.append_log, msg_from_handler)
        self._set_agent("Handler", "done")

        # 3) 调用总结智能体
        self._set_stage("总结中")
        self._set_agent("Summarizer", "in_progress")
        summarizer = SummarizerAgent(self.append_log)
        span_sum_req = str(uuid.uuid4())
        t0 = time.time()
        msg_to_summarizer = build_mcp_message(
            sender=self.name,
            receiver="Summarizer Agent",
            action="summarize",
            content={"type": ticket_type, "ticket": ticket_text, "reply": reply_text},
            trace_id=self.trace_id,
            span_id=span_sum_req,
            parent_id=None,
            stage="summarize",
            severity="info",
            meta={"hint": "request"},
        )
        log_mcp(self.append_log, msg_to_summarizer)
        final_report = summarizer.summarize(ticket_type, ticket_text, reply_text)
        latency_ms = int((time.time() - t0) * 1000)
        msg_from_summarizer = build_mcp_message(
            sender="Summarizer Agent",
            receiver=self.name,
            action="summary_result",
            content={"final_report": final_report},
            trace_id=self.trace_id,
            span_id=str(uuid.uuid4()),
            parent_id=span_sum_req,
            stage="summarize",
            severity="info",
            meta={"latency_ms": latency_ms},
        )
        log_mcp(self.append_log, msg_from_summarizer)
        self._set_agent("Summarizer", "done")

        self.append_log("[INFO] 调度完成，已生成最终报告。")
        self._set_stage("已完成")
        return {
            "type": ticket_type,
            "reply": reply_text,
            "final_report": final_report,
        }
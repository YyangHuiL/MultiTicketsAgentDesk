# -*- coding: utf-8 -*-
"""
MCP（Message Communication Protocol）消息工具
提供 MCP 消息构造与日志辅助函数。
"""
import json
import uuid
from datetime import datetime
from typing import Any, Dict


def build_mcp_message(sender: str, receiver: str, action: str, content: dict, **kwargs: Any) -> dict:
    """构造一条 MCP 协议消息。

    基本结构（向后兼容）：
    {
        "mcp_version": "1.1",
        "msg_id": "唯一ID",
        "sender": "发送者",
        "receiver": "接收者",
        "action": "任务类型",
        "content": { ... },
        "timestamp": "UTC 时间，ISO8601"
    }

    可选高级字段（通过 kwargs 传入）：
    - trace_id: 整体调用链 ID（如一次工单处理的唯一标识）
    - span_id: 当前消息的跨度 ID
    - parent_id: 父跨度 ID（用于关联 request/response）
    - stage: 所属阶段（classify/handle/summarize/...）
    - severity: 日志级别（info/debug/warn/error）
    - correlation_id: 关联 ID（可与外部系统对接）
    - meta: Dict，附加元数据（如 latency_ms、provider、model、metrics 等）
    """
    msg: Dict[str, Any] = {
        "mcp_version": "1.1",
        "msg_id": str(uuid.uuid4()),
        "sender": sender,
        "receiver": receiver,
        "action": action,
        "content": content or {},
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }
    # 合并可选字段
    optional_keys = [
        "trace_id",
        "span_id",
        "parent_id",
        "stage",
        "severity",
        "correlation_id",
        "meta",
    ]
    for k in optional_keys:
        v = kwargs.get(k, None)
        if v is not None:
            msg[k] = v
    return msg


def stringify_mcp(message: dict) -> str:
    """将 MCP 消息转为 JSON 字符串（UTF-8、保留中文）。"""
    return json.dumps(message, ensure_ascii=False)


def log_mcp(append_log, message: dict):
    """将 MCP 消息输出到日志回调。"""
    append_log(f"[MCP] {stringify_mcp(message)}")
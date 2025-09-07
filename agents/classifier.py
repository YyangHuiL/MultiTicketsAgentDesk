# -*- coding: utf-8 -*-
"""
分类智能体（Classifier Agent）
根据简单关键字匹配对工单类型进行判定：退款 / 报修 / 咨询
"""
from typing import Callable


class ClassifierAgent:
    def __init__(self, append_log: Callable[[str], None]):
        self.append_log = append_log
        self.name = "Classifier Agent"

    def classify(self, ticket_text: str) -> str:
        """根据关键字进行简单分类。"""
        text = (ticket_text or "").strip()
        t = "咨询"
        if any(k in text for k in ["退款", "退费", "退钱", "取消订单"]):
            t = "退款"
        elif any(k in text for k in ["坏了", "无法开机", "维修", "保修", "报修", "故障"]):
            t = "报修"
        # 输出内部 log
        self.append_log(f"[Classifier] 判定类型为：{t}")
        return t
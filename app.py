# -*- coding: utf-8 -*-
"""
多智能体工单处理系统（Flask 版）
- 提供 Web 界面：提交工单、实时查看日志与最终结果
- 启动时打印设备信息（模拟 GPU 支持）
"""
import json
import threading
import time
import uuid
from datetime import datetime
from typing import Dict, List

from flask import Flask, jsonify, render_template, request

from agents.scheduler import SchedulerAgent

# 启动时打印设备信息（模拟 CUDA）
print("[INFO] 使用设备: cuda (NVIDIA GPU 加速支持)")

app = Flask(__name__)

# 简单的内存任务存储（仅用于本地测试）
JOBS: Dict[str, Dict] = {}
JOBS_LOCK = threading.Lock()


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

# 新增：时间戳（秒）
def _now_ts() -> float:
    return time.time()


def append_log(job_id: str, text: str):
    """向指定任务追加日志（线程安全）。"""
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return
        line = f"[{_now_str()}] {text}"
        job["logs"].append(line)


def set_stage(job_id: str, stage: str):
    """更新任务阶段（线程安全）。"""
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is not None:
            job["stage"] = stage


def set_agent_status(job_id: str, agent: str, status: str):
    """更新指定智能体状态（线程安全）。status: pending|in_progress|done|error
    同时记录每个智能体的开始/结束时间与耗时（毫秒）。
    """
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            return
        if "agent_status" not in job or not isinstance(job["agent_status"], dict):
            job["agent_status"] = {}
        job["agent_status"][agent] = status

        # 新增：智能体耗时统计
        if "agent_times" not in job or not isinstance(job["agent_times"], dict):
            job["agent_times"] = {}
        if agent not in job["agent_times"] or not isinstance(job["agent_times"][agent], dict):
            job["agent_times"][agent] = {}
        a = job["agent_times"][agent]
        if status == "in_progress":
            if "start_ts" not in a or a.get("start_ts") is None:
                a["start_ts"] = _now_ts()
        elif status in ("done", "error"):
            if "end_ts" not in a or a.get("end_ts") is None:
                a["end_ts"] = _now_ts()
            # 若存在开始时间则计算耗时
            if a.get("start_ts") is not None and a.get("end_ts") is not None:
                a["duration_ms"] = int((a["end_ts"] - a["start_ts"]) * 1000)


def _run_pipeline(job_id: str, ticket_text: str):
    """在后台线程执行多智能体流水线。"""
    try:
        # 任务开始时间
        with JOBS_LOCK:
            if job_id in JOBS:
                JOBS[job_id]["started_at_ts"] = _now_ts()
        set_stage(job_id, "准备中")
        set_agent_status(job_id, "Scheduler", "in_progress")
        append_log(job_id, "[INFO] 任务开始执行，多智能体流水线启动……")
        scheduler = SchedulerAgent(
            lambda msg: append_log(job_id, msg),
            on_stage=lambda st: set_stage(job_id, st),
            on_agent=lambda a, s: set_agent_status(job_id, a, s),
        )
        result = scheduler.run(ticket_text)
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "done"
            JOBS[job_id]["final_reply"] = result.get("final_report")
            JOBS[job_id]["meta"] = result
            JOBS[job_id]["finished_at_ts"] = _now_ts()
            # 计算整体耗时
            st = JOBS[job_id].get("started_at_ts")
            ft = JOBS[job_id].get("finished_at_ts")
            if st and ft:
                JOBS[job_id]["duration_ms"] = int((ft - st) * 1000)
        set_stage(job_id, "已完成")
        set_agent_status(job_id, "Scheduler", "done")
        append_log(job_id, "[INFO] 任务已完成。")
    except Exception as e:  # noqa: E722
        with JOBS_LOCK:
            if job_id in JOBS:
                JOBS[job_id]["status"] = "error"
                JOBS[job_id]["finished_at_ts"] = _now_ts()
                st = JOBS[job_id].get("started_at_ts")
                ft = JOBS[job_id].get("finished_at_ts")
                if st and ft:
                    JOBS[job_id]["duration_ms"] = int((ft - st) * 1000)
        set_stage(job_id, "错误")
        set_agent_status(job_id, "Scheduler", "error")
        append_log(job_id, f"[ERROR] 任务执行失败：{e}")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/submit", methods=["POST"]) 
def submit():
    """提交工单，返回任务 ID。支持表单或 JSON。"""
    ticket_text = None
    if request.is_json:
        data = request.get_json(silent=True) or {}
        ticket_text = (data.get("ticket") or "").strip()
    else:
        ticket_text = (request.form.get("ticket") or "").strip()

    if not ticket_text:
        return jsonify({"ok": False, "error": "工单内容不能为空"}), 400

    job_id = str(uuid.uuid4())
    with JOBS_LOCK:
        JOBS[job_id] = {
            "status": "running",
            "stage": "排队中",
            "logs": [],
            "final_reply": None,
            "created_at": _now_str(),
            # 新增：整体任务计时字段
            "started_at_ts": None,
            "finished_at_ts": None,
            "duration_ms": None,
            # 智能体状态与计时
            "agent_status": {
                "Scheduler": "pending",
                "Classifier": "pending",
                "Handler": "pending",
                "Summarizer": "pending",
            },
            "agent_times": {
                "Scheduler": {},
                "Classifier": {},
                "Handler": {},
                "Summarizer": {},
            },
        }

    # 启动后台线程处理
    t = threading.Thread(target=_run_pipeline, args=(job_id, ticket_text), daemon=True)
    t.start()

    return jsonify({"ok": True, "job_id": job_id})


@app.route("/status")
def status():
    """轮询接口：返回任务状态、日志与最终结果。"""
    job_id = request.args.get("job_id", "").strip()
    if not job_id:
        return jsonify({"ok": False, "error": "缺少 job_id"}), 400

    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return jsonify({"ok": False, "error": "任务不存在"}), 404
        data = {
            "ok": True,
            "job_id": job_id,
            "status": job["status"],
            "stage": job.get("stage"),
            "logs": job["logs"],
            "final_reply": job["final_reply"],
            "agent_status": job.get("agent_status", {}),
            # 新增：计时信息
            "timing": {
                "started_at_ts": job.get("started_at_ts"),
                "finished_at_ts": job.get("finished_at_ts"),
                "duration_ms": job.get("duration_ms"),
            },
            "agent_times": job.get("agent_times", {}),
        }
    return jsonify(data)


if __name__ == "__main__":
    # 开发环境运行 Flask
    app.run(host="0.0.0.0", port=5000, debug=True)
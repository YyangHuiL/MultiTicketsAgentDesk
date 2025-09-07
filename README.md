# 多智能体工单处理系统（Flask + MCP + Qwen / NVIDIA 可选）

一个带 Web 界面的多智能体系统，模拟多个 AI 智能体协作处理用户提交的客服工单。系统以“分类 → 处理 → 总结”的流水线完成工单处理，并在前端实时展示日志与中间过程，可一键下载日志与最终回复，用于演示多智能体编排与可视化闭环。

## 功能亮点
- 多智能体协作：Scheduler / Classifier / Handler / Summarizer 四个智能体协同处理
- MCP 协议日志：所有智能体通信统一以 MCP(JSON) 结构化记录，v1.1 支持 trace_id/span_id/parent_id/stage/severity/meta，并在前端实时呈现
- 可视化全链路：
  - 顶部总耗时、开始/结束时间自动计算显示
  - 四个智能体卡片逐步点亮并显示各阶段耗时
  - 日志与最终回复支持一键下载（.txt）
- 模型接入（默认阿里云百炼）：
  - DashScope（Qwen 系列）默认启用，Key 缺失时自动切换到本地模拟，保证可用
  - 可选 NVIDIA 技术栈：
    - NIM（OpenAI 兼容）直连，无新增依赖
    - NeMo Guardrails（B）基础 PII 脱敏（可选安装）
    - Triton Inference（C）占位/可选接入，连通失败自动回退
- 开箱即用：本地执行 `python app.py` 即可启动

## 目录结构
```
.
├── app.py                  # Flask 主程序（路由、异步任务、日志轮询）
├── config.py               # 配置（模型提供方/密钥/模型名等）
├── requirements.txt        # 依赖
├── templates/
│   └── index.html          # 前端页面（原生 HTML/CSS/JS；可视化与下载功能）
├── utils/
│   └── mcp.py              # MCP 消息构造与日志封装
└── agents/
    ├── scheduler.py        # 调度：编排全流程
    ├── classifier.py       # 分类：退款 / 报修 / 咨询（关键字规则）
    ├── handler.py          # 处理：调用模型（DashScope / NIM / Triton / 本地模拟）
    └── summarizer.py       # 总结：整合最终报告
```

## 工作流程
1) 用户提交工单文本
2) Scheduler 依次调用 Classifier → Handler → Summarizer
3) 各阶段以 MCP 消息写入日志；前端轮询实时渲染
4) 最终在右侧展示“【最终报告】”，并统计总耗时与阶段耗时

## 环境要求
- Python 3.10+（建议 3.11/3.12/3.13）
- 网络可用（若需真实调用云端模型）

## 安装与启动
```bash
pip install -r requirements.txt
python app.py
```
启动后访问：http://127.0.0.1:5000/

## 配置说明（config.py）
默认使用阿里云百炼（DashScope），未配置 Key 时自动使用本地模拟。
```python
# DashScope（默认）
DASHSCOPE_API_KEY = "YOUR_DASHSCOPE_API_KEY"  # 填入你的真实 Key
DASHSCOPE_MODEL   = "qwen-turbo"               # 如：qwen-turbo/qwen-plus/qwen-max

# 提供方选择：dashscope | nim(nvidia) | triton
PROVIDER = "dashscope"

# NVIDIA NIM（OpenAI 兼容，可选）
NIM_API_BASE = ""            # 例如：https://your-nim-endpoint/v1
NIM_API_KEY  = "YOUR_NIM_API_KEY"
NIM_MODEL    = "meta/llama-3.1-8b-instruct"  # 示例

# NVIDIA Triton（占位/可选）
TRITON_URL         = ""      # 例如：localhost:8000
TRITON_MODEL_NAME  = ""      # 例如：your_triton_model

# Guardrails 说明：若本机安装 nemoguardrails，将自动启用基础 PII 脱敏；未安装则不生效
```

### 启用不同提供方
- DashScope（默认）
  - 只需在 `config.py` 写入 `DASHSCOPE_API_KEY`（可选）。不写也可体验本地模拟。
- NVIDIA NIM（OpenAI 兼容）
  - 设置 `PROVIDER = "nim"` 或 `"nvidia"`
  - 配置 `NIM_API_BASE`、`NIM_API_KEY`、`NIM_MODEL`
  - 无需新增依赖，后端直接以 OpenAI 兼容接口调用
- NeMo Guardrails（B）基础 PII 脱敏
  - `pip install nemoguardrails`
  - 无需改代码；安装后自动对输入/输出进行手机号、邮箱等敏感信息的基础脱敏
- Triton（C）占位/可选接入
  - `pip install tritonclient[all]`
  - 设置 `PROVIDER = "triton"`，并配置 `TRITON_URL`、`TRITON_MODEL_NAME`
  - 若连通失败会自动回退到默认提供方，保证不中断

## 使用方式
- 在页面左侧输入工单，如“我想申请退款，订单号 123456”，点击提交
- 实时日志面板展示 MCP 消息与阶段信息；上方显示总耗时和开始/结束时间
- 四个智能体卡片按顺序点亮并显示各阶段耗时
- 右侧为最终报告；右上角可一键下载“处理日志”和“最终回复”

## MCP 日志与可观测性（v1.1）
- 字段说明：
  - 基础：mcp_version、msg_id、sender、receiver、action、content、timestamp
  - 扩展：trace_id、span_id、parent_id、stage、severity、meta（如 latency_ms、provider、model 等）
- 链路追踪：
  - 每次工单处理生成一个全局 trace_id（贯穿 classify/handle/summarize 全链路）
  - 每个阶段都有 request/response 两条日志，response 的 parent_id 指向对应 request 的 span_id
- 查看方法：
  - 直接在前端日志面板按 trace_id 搜索，即可串联出完整链路与阶段耗时
- 示例（节选）：
```json
{"mcp_version":"1.1","sender":"Scheduler Agent","receiver":"Handler Agent","action":"handle","content":{"type":"...","ticket":"..."},"timestamp":"...","trace_id":"<trace>","span_id":"<span-req>","parent_id":null,"stage":"handle","severity":"info","meta":{"hint":"request"}}
{"mcp_version":"1.1","sender":"Handler Agent","receiver":"Scheduler Agent","action":"handle_result","content":{"reply":"...","model":"meta/llama-3.1-8b-instruct"},"timestamp":"...","trace_id":"<trace>","span_id":"<span-resp>","parent_id":"<span-req>","stage":"handle","severity":"info","meta":{"latency_ms":532,"provider":"nim","model":"meta/llama-3.1-8b-instruct"}}
```
- 兼容性：
  - 对旧逻辑完全兼容；未安装 Guardrails/Triton/NIM 也不影响日志输出
  - 字段按需出现，缺省时自动省略或使用安全默认值
- 相关代码：
  - 构造与封装：<mcfile name="mcp.py" path="c:\Users\h2091\Desktop\hackathon\utils\mcp.py"></mcfile>
  - 生成 trace 与阶段日志：<mcfile name="scheduler.py" path="c:\Users\h2091\Desktop\hackathon\agents\scheduler.py"></mcfile>

## 后端接口
- POST /submit
  - Body：`{"ticket": "..."}` 或 form-data `ticket=...`
  - 返回：`{"ok": true, "job_id": "<uuid>"}`
- GET /status?job_id=...
  - 返回：
    - `status`: running | done | error
    - `logs`: 日志数组（包含 MCP）
    - `final_reply`: 最终报告文本

## 扩展与定制
- 分类规则：编辑 `agents/classifier.py` 的中文关键字
- Prompt 与模型：在 `agents/handler.py` 中调整 Prompt 或切换模型分支
- 前端行为：`templates/index.html` 内可调整轮询频率与 UI 文案
- MCP 字段与链路：在 <mcfile name="mcp.py" path="c:\Users\h2091\Desktop\hackathon\utils\mcp.py"></mcfile> 和 <mcfile name="scheduler.py" path="c:\Users\h2091\Desktop\hackathon\agents\scheduler.py"></mcfile> 可扩展结构字段与链路生成

## 常见问题（FAQ）
1) 页面无响应 / 接口 404
- 确认控制台已显示运行地址；若端口被占用，修改 `app.py` 中端口

2) 模型调用失败或很慢
- DashScope：检查 `DASHSCOPE_API_KEY` 与网络
- NIM / Triton：检查对应地址、密钥或服务连通性
- 任一失败将自动回退到可用提供方或本地模拟，保证流程不中断

3) 日志或耗时不更新
- 浏览器检查控制台网络错误；确认 `/status` 正常返回

## 安全与合规
- 若安装了 NeMo Guardrails，将自动进行基础 PII 脱敏；规则可继续扩展
- 请勿在客户端或仓库中泄露真实密钥；建议通过环境变量或私密配置管理

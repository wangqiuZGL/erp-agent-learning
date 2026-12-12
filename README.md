# ERP Agent 学习笔记

从最小模型调用开始，逐步实现 ERP Agent。每课只保留关键概念、可运行代码和面试要点。

## 课程记录

- [第一课：Agent 最小架构、Function Calling 与 MCP](notes/lesson01.md)
- [第二课：最小大模型调用](notes/lesson02.md) · [代码](lessons/lesson02_minimal_llm.py)
- [第三课：FastAPI 与 SSE 网页流式对话](notes/lesson03.md) · [后端](lessons/lesson03_web/app.py) · [页面](lessons/lesson03_web/index.html)
- [第四课：最小 Function Calling](notes/lesson04.md) · [代码](lessons/lesson04_function_calling.py)
- [第五课：MCP 工具发现与调用](notes/lesson05.md) · [代码](lessons/lesson05_mcp) · [时序图](figures/lesson05-mcp-sequence.md)
- [第六课：多步 Agent Loop 与调用护栏](notes/lesson06.md) · [代码](lessons/lesson06_agent_loop) · [流程图](figures/lesson06-agent-loop.md)
- [第七课：AI 任务规划与程序执行边界](notes/lesson07.md) · [代码](lessons/lesson07_planning) · [职责图](figures/lesson07-responsibilities.md) · [参数时序图](figures/lesson07-data-binding.md)
- [前三课面试简答](notes/interview-basics.md)：Agent、模型调用、TextDecoder、yield、异步与 SSE。

## 运行第二课（Windows PowerShell）

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# 编辑 .env，填写自己的 DEEPSEEK_API_KEY
.\.venv\Scripts\python.exe -X utf8 lessons\lesson02_minimal_llm.py
```

`.env` 存放本地密钥，已由 `.gitignore` 排除。运行会调用 DeepSeek API 并产生对应服务用量。这个示例是单次模型问答，尚未接入 ERP 工具。

## 运行第三课

完成上面的环境安装和 `.env` 配置后，在仓库根目录执行：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m uvicorn lessons.lesson03_web.app:app --host 127.0.0.1 --port 8003 --reload
```

访问 <http://127.0.0.1:8003> 使用网页；<http://127.0.0.1:8003/docs> 查看接口。按 `Ctrl+C` 停止服务。

本课每次请求独立处理，不保存历史；前后端由同一个服务提供，无需额外配置 CORS。

## 运行第四课

沿用同一份依赖和 `.env`，在仓库根目录执行：

```powershell
.\.venv\Scripts\python.exe -X utf8 lessons\lesson04_function_calling.py
# 更换问题：观察已知型号、未知型号和不需要工具的问题
.\.venv\Scripts\python.exe -X utf8 lessons\lesson04_function_calling.py "请查询 BP-002 的库存。"
.\.venv\Scripts\python.exe -X utf8 lessons\lesson04_function_calling.py "请查询 BP-999 的库存。"
.\.venv\Scripts\python.exe -X utf8 lessons\lesson04_function_calling.py "你好"
```

工具使用明确标注的模拟库存（BP-001 为 30 件，BP-002 为 0 件）；模型调用是真实 API 调用。终端展示模型提出的参数、Python 工具执行结果和模型最终回答。本课独立演示工具调用闭环，尚未接入第三课网页、真实 ERP 或 MCP。

## 运行第五课（独立 Python 3.11+ 环境）

前四课环境可以保留。以下命令使用 uv 安装独立Python并创建 `.venv-mcp`；若已有Python3.11+，也可直接用该解释器创建虚拟环境后安装 `requirements-mcp.txt`。

```powershell
.\.venv\Scripts\python.exe -m pip install uv
.\.venv\Scripts\python.exe -m uv python install 3.11
.\.venv\Scripts\python.exe -m uv venv .venv-mcp --python 3.11
.\.venv\Scripts\python.exe -m uv pip install --python .venv-mcp\Scripts\python.exe -r requirements-mcp.txt
# 不访问模型：先检查MCP工具发现和执行
.\.venv-mcp\Scripts\python.exe -X utf8 lessons\lesson05_mcp\client.py --inspect
# 完整模型调用：复用根目录.env
.\.venv-mcp\Scripts\python.exe -X utf8 lessons\lesson05_mcp\client.py
```

默认由客户端启动stdio Server子进程，无需单独开服务。HTTP进阶模式、时序图及面试简答见第五课笔记。当前Server查询模拟库存，尚未接入真实ERP。

## 运行第六课

复用第五课 `.venv-mcp` 环境和根目录 `.env`，无需安装新依赖：

```powershell
.\.venv-mcp\Scripts\python.exe -X utf8 -m lessons.lesson06_agent_loop.client
# 离线检查循环控制，不调用模型
.\.venv-mcp\Scripts\python.exe -X utf8 -m unittest lessons.lesson06_agent_loop.test_loop -v
```

三个工具依次提供模拟库存、确定性缺口计算和模拟供应商报价。默认最多6次模型请求、8次工具尝试，总超时180秒；可用 `--max-model-calls` 和 `--max-tool-calls` 调整次数上限。本课尚未整合网页，也没有下单能力。

## 运行第七课

复用 `.venv-mcp`，安装LangGraph后运行：

```powershell
.\.venv\Scripts\python.exe -m uv pip install --python .venv-mcp\Scripts\python.exe -r requirements-graph.txt
.\.venv-mcp\Scripts\python.exe -X utf8 -m lessons.lesson07_planning.client
# 更换目标，看AI生成不同长度的计划
.\.venv-mcp\Scripts\python.exe -X utf8 -m lessons.lesson07_planning.client "只查库存，不需要计算缺口，也不要查询供应商。"
# AI计划3步，程序因库存足够跳过后续查询
.\.venv-mcp\Scripts\python.exe -X utf8 -m lessons.lesson07_planning.client --demand 10
# 无模型调用的控制逻辑测试
.\.venv-mcp\Scripts\python.exe -X utf8 -m unittest lessons.lesson07_planning.test_workflow -v
```

AI生成计划，程序校验参数来源并控制执行；日志明确标注AI与程序。已确认参数通过 `--part-code`、`--demand`、`--max-lead-days` 提供，默认使用BP-001/100件/7天；本课没有自然语言参数抽取、持久化恢复或写操作。

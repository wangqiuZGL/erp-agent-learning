# ERP Agent 学习笔记

从最小模型调用开始，逐步实现 ERP Agent。每课只保留关键概念、可运行代码和面试要点。

## 课程记录

- [第一课：Agent 最小架构、Function Calling 与 MCP](notes/lesson01.md)
- [第二课：最小大模型调用](notes/lesson02.md) · [代码](lessons/lesson02_minimal_llm.py)
- [第三课：FastAPI 与 SSE 网页流式对话](notes/lesson03.md) · [后端](lessons/lesson03_web/app.py) · [页面](lessons/lesson03_web/index.html)
- [第四课：最小 Function Calling](notes/lesson04.md) · [代码](lessons/lesson04_function_calling.py)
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

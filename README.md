# ERP Agent 学习笔记

从最小模型调用开始，逐步实现 ERP Agent。每课只保留关键概念、可运行代码和面试要点。

## 课程记录

- [第一课：Agent 最小架构、Function Calling 与 MCP](notes/lesson01.md)
- [第二课：最小大模型调用](notes/lesson02.md) · [代码](lessons/lesson02_minimal_llm.py)
- [第三课：FastAPI 与 SSE 网页流式对话](notes/lesson03.md) · [后端](lessons/lesson03_web/app.py) · [页面](lessons/lesson03_web/index.html)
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

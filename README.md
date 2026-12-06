# ERP Agent 学习笔记

从最小模型调用开始，逐步实现 ERP Agent。每课只保留关键概念、可运行代码和面试要点。

## 课程记录

- [第一课：Agent 最小架构、Function Calling 与 MCP](notes/lesson01.md)
- [第二课：最小大模型调用](notes/lesson02.md) · [代码](lessons/lesson02_minimal_llm.py)

## 运行第二课（Windows PowerShell）

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# 编辑 .env，填写自己的 DEEPSEEK_API_KEY
.\.venv\Scripts\python.exe -X utf8 lessons\lesson02_minimal_llm.py
```

`.env` 存放本地密钥，已由 `.gitignore` 排除。运行会调用 DeepSeek API 并产生对应服务用量。这个示例是单次模型问答，尚未接入 ERP 工具。

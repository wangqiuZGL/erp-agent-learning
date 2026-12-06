# 第三课：FastAPI 与 SSE 网页流式对话

## 两段流式链路

浏览器 POST JSON → FastAPI → DeepSeek 流式 API → 后端将文本增量编码为 SSE → 浏览器追加文本。

- **FastAPI**：Python Web 框架，定义 URL 对应的处理函数。
- **Uvicorn**：运行 FastAPI 应用的 ASGI 服务程序。
- **HTTP**：本课通过 POST 发送 JSON，一次响应中持续返回事件。
- **Pydantic**：从 JSON 构建请求对象，校验字段类型和长度。
- **async/await**：等待网络时让出执行权；不代表自动开启线程，也不会自动加速模型。
- **异步生成器**：通过 `yield` 分次产出数据，供 `StreamingResponse` 持续发送。
- **SSE**：服务端向浏览器发送文本事件，响应类型为 `text/event-stream`。

## 核心写法

```python
@app.post("/api/chat/stream")
async def chat(body: ChatRequest, request: Request):
    async def generate():
        # 实际代码从模型 stream 中持续读取文本。
        yield 'event: token\ndata: {"content":"你好"}\n\n'
        yield 'event: done\ndata: {}\n\n'
    return StreamingResponse(generate(), media_type="text/event-stream")
```

- `stream=True`：SDK 返回流；从 `chunk.choices[0].delta.content` 读取增量。
- `yield`：把一份数据交给响应；生成器后续还能继续执行。
- 一个 SSE 事件以空行结束，内容中的换行通过 JSON 转义。
- 本课定义 `token`、`done`、`error` 三种事件名；`token` 事件载荷可能含多个模型 Token，事件名是应用约定。

## 前端读取

```javascript
const response = await fetch('/api/chat/stream', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ message: question }),
});
const reader = response.body.getReader();
```

- 原生 `EventSource` 主要用于 GET；本课需要 POST 消息，因此用 `fetch` 读取流，再解析 SSE。
- 网络块不等于事件边界：先用 `TextDecoder` 流式解码，累积字符串，再按 `\n\n` 拆事件。
- 前端解析器只处理本后端固定格式（LF 换行、单行 JSON data），不是通用 SSE 客户端。
- 使用 `textContent` 追加回答，避免把模型文本当 HTML 执行。

## 易错点

- 模型→后端、后端→浏览器都需要流式处理；只设置模型 `stream=True` 不保证网页实时显示。
- 请求校验失败或缺密钥：在流开始前用 HTTP 状态码报错；响应开始后模型出错：发送 `error` 事件。
- 处理 Token 上限截断、网络提前关闭与断开后的资源释放。
- API Key 保留在后端 `.env`；浏览器只向本地后端发送问题。
- 流式输出改善等待体验，不保证总生成时间减少；反向代理缓冲也可能影响显示。
- 当前只做单次问答，没有多轮消息历史、ERP 工具、自动重连和事件回放。

## 运行

在仓库根目录安装 `requirements.txt` 并配置 `.env`，执行：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m uvicorn lessons.lesson03_web.app:app --host 127.0.0.1 --port 8003 --reload
```

浏览器打开 <http://127.0.0.1:8003>；接口文档在 `/docs`；`Ctrl+C` 停止。

## 面试要点

前端 POST 用户消息，FastAPI 使用异步客户端调用模型流，再把文本增量转换为 SSE。前端通过 fetch 读取响应，处理网络分块并逐段更新页面。两段链路都采用流式处理，密钥保留在后端。

参考：[FastAPI 流式响应](https://fastapi.tiangolo.com/advanced/custom-response/) · [DeepSeek Chat Completions](https://api-docs.deepseek.com/api/create-chat-completion/)

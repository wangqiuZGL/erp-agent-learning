# 前三课面试简答

以下是根据前三课知识点整理的练习题，不代表特定公司的题频统计。

## 第一课：Agent 与工具

**1. Agent 与普通模型问答有什么区别？**

模型问答主要生成回复；本项目的 Agent 还组织模型决策、工具执行和结果反馈，循环推进任务。

**2. Function Calling 是模型直接执行函数吗？**

不是。模型输出工具名称和结构化参数，由应用程序校验、执行，再把结果交回模型。

**3. MCP 与 Function Calling 有什么区别？**

Function Calling 负责模型如何提出工具调用；MCP 负责应用如何统一发现、访问外部工具等能力，两者可以配合使用。

**4. 所有工具都需要 MCP 吗？**

不需要。少量内部工具可直接封装函数或 HTTP 调用；需要多个 AI 应用复用、工具服务独立维护时，再考虑 MCP。

## 第二课：模型调用

**5. API Key、Base URL、Model 分别是什么？**

API Key 用于鉴权和关联用量，Base URL 指定服务地址，Model 指定调用的模型。

**6. 为什么调用 DeepSeek 却导入 OpenAI？**

OpenAI 在这里是 SDK 客户端名称。DeepSeek 支持兼容的接口格式，实际请求目标由 Base URL 决定。

**7. system、user、assistant 三种消息角色有什么区别？**

system 表示应用设置的行为要求，user 表示用户输入，assistant 表示模型回复。

**8. 模型会自动记住上次请求吗？**

本课使用的 Chat Completions 调用不会自动保留会话；多轮对话需要应用管理并传入所需历史消息。

**9. Token 是什么？max_tokens 控制什么？**

Token 是模型处理文本的计量单位，不等于字符。max_tokens 限制生成长度，设置过小可能截断回答。

## 第三课：Web 与流式传输

**10. FastAPI 与 Uvicorn 有什么区别？**

FastAPI 用来定义接口、校验请求和组织响应；Uvicorn 是运行这个应用的 ASGI 服务程序。

**11. Pydantic 起什么作用？**

根据声明的字段类型和约束解析、校验数据。本项目用它检查 message 的类型与长度。

**12. async/await 的作用是什么？**

在等待支持异步的网络等操作时让出执行权，使事件循环可以处理其他任务；它不代表自动开线程，也不会自动加速模型。

**13. async 函数里放同步阻塞代码会怎样？**

直接执行仍可能阻塞事件循环。应使用异步库，或把合适的阻塞操作放到线程池等执行环境。

**14. yield 与 return 有什么区别？**

return 返回结果并结束本次函数执行；yield 产出一个值并暂停生成器，下次迭代可以从暂停处继续。

```python
def pieces():
    yield "你好"
    yield "，世界"
```

调用 pieces() 得到生成器，迭代时才逐个产出内容；yield 本身不会自动发送网络数据。

**15. 什么是异步生成器？StreamingResponse 怎么使用它？**

包含 yield 的 async def 可以定义异步生成器。StreamingResponse 持续消费它产出的数据，构成流式响应。

**16. SSE 是什么？与 WebSocket 有什么区别？**

SSE 基于 HTTP，让服务端持续发送文本事件；WebSocket 提供双向消息通信。本项目用 POST 发送问题，用 SSE 响应返回答案。

**17. SSE 的事件怎么分隔？**

事件以空行结束，event 指定事件类型，data 携带数据。本课后端固定发送 LF 换行和单行 JSON data。

```text
event: token
data: {"content":"你好"}

```

**18. 模型 stream=True，就能让网页流式显示吗？**

还不够。后端也要持续转发，前端要增量读取和渲染，代理层也应避免缓冲整份响应。

**19. 为什么用 fetch，而不是 EventSource？**

原生 EventSource 主要建立 GET 事件流连接。本项目需要 POST JSON 提交问题，因此用 fetch 读取响应并自行解析 SSE。

**20. TextDecoder 是什么？为什么需要它？**

网络读取返回字节数据，TextDecoder 把字节解码成字符串，默认采用 UTF-8。

```javascript
buffer += decoder.decode(value, { stream: true });
```

**21. decode 的 stream: true 有什么作用？**

保留当前块末尾不完整的字符字节，等待下一块补齐。例如一个中文字符的 UTF-8 字节可能跨两个网络块，避免分块独立解码造成乱码。

它与模型请求里的 stream=True 属于不同层面的参数。

**22. 为什么前端要用 buffer，不能每次 read 后直接 JSON.parse？**

网络块不等于 SSE 事件：一个事件可能拆成几块，也可能一块包含多个事件。先缓存并按空行拆出完整事件，再解析其中的 JSON。

**23. 为什么用 textContent 显示模型回答？**

它把内容作为纯文本，不会像 innerHTML 一样把模型输出解析成 HTML，有助于避免 XSS。

**24. 流式过程中出错，如何通知前端？**

响应开始前可以用 HTTP 错误状态码；响应开始后通常不能再改状态码，本项目通过 error 事件报告失败，并在前端恢复按钮状态。

## 易混概念

- 模型 Token、模型返回的 chunk、网络读取块、SSE 事件不是一一对应关系。
- TextDecoder 解决字节如何变成文本；buffer 解决事件边界；JSON.parse 解决完整 JSON 如何变成对象。
- SSE 自动重连属于原生 EventSource 客户端能力；本课 fetch 实现没有自动重连或事件回放。
- 流式输出主要改善等待体验，不保证模型总生成时间减少。

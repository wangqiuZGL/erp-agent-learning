# 第五课：把本地工具拆成 MCP 服务

## 先比较第四课与第五课

第四课：客户端手写 TOOLS → 模型提出调用 → 客户端直接执行库存函数。

第五课：客户端向 MCP Server 获取工具说明 → 转换成模型 tools → 模型提出调用 → 客户端通过 MCP 请求 Server 执行函数。

库存仍是模拟字典；模型服务是真实 DeepSeek API。Server 当前还没有连接真实 ERP。接入时替换 Server 内的查询实现为 ERP HTTP 请求，客户端继续使用同一工具接口。

![完整时序图](../figures/lesson05-mcp-sequence.png)

[可编辑 Mermaid 图](../figures/lesson05-mcp-sequence.md)

## 三个角色

| 角色 | 本课代码 | 职责 |
| --- | --- | --- |
| Host 应用 / MCP Client | client.py | 调模型、发现工具、发送MCP调用、回填工具结果 |
| 模型 | DeepSeek API | 根据问题和工具说明选择工具、生成参数、总结结果 |
| MCP Server | server.py | 声明工具、校验输入、执行库存函数、返回结果 |

MCP Client 是应用程序里的协议连接部分；不是大模型本身。本课 Server 不调用模型，也不需要模型密钥。

## 两段通信

- **应用 ↔ 模型**：HTTP 模型 API，沿用第四课 Function Calling。
- **应用 ↔ MCP Server**：默认 stdio，即本地子进程的标准输入/输出管道；不需要端口，也不经过HTTP。
- 进阶模式可切换 **Streamable HTTP**：Server 监听本机9005端口，客户端连接 `/mcp`。
- 第三课网页回答的 SSE 与这里的 MCP 通信是不同用途。本课 HTTP 模式使用 Streamable HTTP，不是旧的独立 SSE 传输模式。

## 顺着一次请求看数据

1. 客户端启动 server.py 子进程，initialize 完成协议初始化和能力协商。
2. 客户端调用 list_tools（协议方法 tools/list），取得 name、description、inputSchema。
3. 客户端把 inputSchema 映射成模型工具格式里的 parameters；工具说明自动来自 Server，仍需适配模型 API 格式。
4. 用户问“BP-001库存多少”，客户端把问题和工具说明一起发给模型。
5. 模型返回 tool_calls，包含 query_inventory 和 JSON 参数；还没有执行函数。
6. 客户端校验名称、参数后，调用 session.call_tool（协议方法 tools/call）。
7. Server 执行 query_inventory，返回 structuredContent，含 found=true、available_stock=30、source=mock。
8. 客户端把数据放入 role=tool 消息，并关联模型返回的 tool_call_id，再请求模型生成回答。

## Server 最重要的几行

```python
from typing import Any
from mcp.server.fastmcp import FastMCP
mcp = FastMCP("lesson05-inventory")

@mcp.tool()
def query_inventory(part_code: str) -> dict[str, Any]:
    """根据零件编码查询模拟库存。"""
    return {"source": "mock", "part_code": part_code, "available_stock": 30}

mcp.run(transport="stdio")
```

上面是结构示意；完整实现含数据查找、长度、严格类型与空白校验。

- **装饰器 @mcp.tool()**：向Server注册函数为MCP工具，不是立即执行函数。
- **类型标注**：提供参数类型信息，SDK据此生成Schema并验证输入；Annotated + Field补充长度等约束。
- **文档字符串**：成为工具描述，帮助模型理解用途。
- **FastMCP**：这里使用固定版本官方 `mcp` SDK 自带的封装，不是另一个独立 `fastmcp` 包。
- **dict[str, Any]**：声明返回一个字符串键字典。在本课固定SDK中，这个标注支持生成结构化输出；仅写dict时，客户端拿到的可能只是文本内容。
- stdio模式 stdout 用来传协议，业务日志写 stderr；不要直接 print 到Server的stdout。

## Client 的三步

```python
await session.initialize()
discovered = await session.list_tools()
result = await session.call_tool("query_inventory", {"part_code": "BP-001"})
```

这三行自身不涉及大模型，可以在没有API Key时运行；完整客户端在发现之后才让模型选择工具。

```python
{
    "type": "function",
    "function": {
        "name": tool.name,
        "description": tool.description,
        "parameters": tool.inputSchema,
    },
}
```

这是 MCP 工具 → 模型工具的适配关系。本课再为参数加上禁止额外字段的客户端限制。

- **async with**：管理异步资源的进入和退出；此处用于连接、会话和子进程清理。
- **sys.executable**：当前运行客户端的Python解释器路径，确保Server使用同一环境。
- **structuredContent**：MCP工具的结构化结果；isError用于区分工具执行错误。
- 型号未找到是正常业务结果 found=false，不是协议失败；库存0也不是调用失败。
- tool_call_id属于模型的调用记录；MCP协议另有请求ID，两者不是同一个标识。

## 运行顺序

需要Python 3.11+，本机已建立独立 `.venv-mcp` 环境。环境安装命令见仓库README。

```powershell
# 1. 不调用模型，先看Server提供了什么工具、能否执行
.\.venv-mcp\Scripts\python.exe -X utf8 lessons\lesson05_mcp\client.py --inspect
# 2. 再运行“模型选工具 → MCP执行 → 模型总结”完整过程
.\.venv-mcp\Scripts\python.exe -X utf8 lessons\lesson05_mcp\client.py
# 3. 检查MCP协议和业务边界（不消耗模型额度）
.\.venv-mcp\Scripts\python.exe -X utf8 -m lessons.lesson05_mcp.verify
```

默认客户端自动启动和退出Server，不需要额外开终端。`--inspect` 中的查询由程序固定发起，不能当作“模型选对工具”的证据。

进阶：两个终端分别启动HTTP Server和Client：

```powershell
# 终端A
.\.venv-mcp\Scripts\python.exe -X utf8 lessons\lesson05_mcp\server.py --http
# 终端B
.\.venv-mcp\Scripts\python.exe -X utf8 lessons\lesson05_mcp\client.py --url http://127.0.0.1:9005/mcp
```

## 面试简答

**1. 为什么使用 Function Calling？**

把自然语言需求转成明确的工具名和结构化参数，便于程序校验和执行，也能利用模型之外的实时数据与操作能力。

**2. Function Calling 是否比普通JSON输出更好？**

工具调用有专门的声明、调用和结果关联机制，适合表达行动；普通JSON输出适合返回结构化答案。选择取决于任务，不是所有JSON输出都需要工具调用。

**3. 为什么引入MCP？**

统一工具发现和调用方式，让同一套工具服务可被多个兼容AI应用复用，也能把工具实现与模型应用分别维护。

**4. MCP能替代Function Calling吗？**

不能简单替代。MCP连接应用与工具；Function Calling让模型提出调用。本课先从MCP发现工具，再转换成模型能理解的格式。

**5. MCP有什么代价，什么时候不用？**

增加进程或服务管理、连接、协议适配、超时和错误处理。少量内部工具直接函数调用或HTTP封装可能更简单。

**6. 有HTTP接口了，为什么还需要MCP？**

HTTP接口本身不一定提供统一的AI工具发现与描述方式。MCP增加这层标准约定；已有接口也可以直接封装为模型工具，不必强行迁移。

**7. MCP是否自动保证工具选择正确和操作安全？**

不会。仍需清晰描述、参数与业务校验、权限、审批、幂等和评测；协议接通不代表业务结果正确。

**8. stdio与Streamable HTTP怎么选？**

stdio适合本地子进程集成，客户端管理其生命周期；Streamable HTTP适合独立网络服务。网络服务还需要认证、访问控制等部署设计。

## 验证记录

- stdio、Streamable HTTP两种模式均通过9项集成断言：发现工具、必填Schema、正常库存、零库存、未找到、3种非法参数和未知工具。
- 两种模式均完成一次真实模型闭环：模型选query_inventory，MCP返回BP-001模拟库存30件，模型明确回答模拟结果。
- Mermaid CLI已渲染时序图并检查箭头与文字；图源和Markdown中的Mermaid一致。

参考：[官方SDK v1.26.0文档](https://github.com/modelcontextprotocol/python-sdk/tree/v1.26.0) · [DeepSeek工具调用](https://api-docs.deepseek.com/guides/tool_calls/)

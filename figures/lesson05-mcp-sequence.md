# 第五课：模型调用与 MCP 的分工

客户端同时连接模型和MCP Server。默认使用stdio与本地Server子进程通信；可选Streamable HTTP模式。模型不会直接连接MCP Server。

```mermaid
sequenceDiagram
    autonumber
    participant User as 用户
    participant App as 客户端程序<br/>模型调用 + MCP Client
    participant Model as DeepSeek 模型
    participant Server as MCP Server<br/>库存函数 + 模拟数据
    App->>Server: 初始化连接，tools/list
    Server-->>App: 工具名称、描述、inputSchema
    User->>App: 查询 BP-001 库存
    App->>Model: 第一次请求：问题 + 转换后的 tools
    Model-->>App: tool_calls：query_inventory，BP-001
    Note over App: 校验工具名称和参数
    App->>Server: tools/call：函数名 + 参数
    Note over Server: 执行 query_inventory
    Server-->>App: 模拟库存：30 件
    App->>Model: 第二次请求：历史消息 + 工具结果
    Model-->>App: 根据结果生成自然语言回答
    App-->>User: 显示回答
```

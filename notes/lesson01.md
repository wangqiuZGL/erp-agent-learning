# 第一课：Agent 最小架构

## 执行流程

网页 → 后端 → 模型提出工具调用 → 程序执行工具 → 结果反馈模型 → 返回回答。

- **LLM**：理解输入、提出调用、生成回答。
- **工具**：执行具体操作，如查询库存、创建订单。
- **Agent Loop**：反复调用模型、执行工具、反馈结果，直到结束或需要人工介入。
- 工具结果需要关联调用 ID；程序需要管理消息历史、调用上限和错误处理。

## Function Calling 与 MCP

| 项目 | Function Calling | MCP |
| --- | --- | --- |
| 作用 | 模型输出工具名称和结构化参数 | 应用统一发现和访问工具、资源等能力 |
| 执行者 | 应用程序执行工具 | MCP Server 执行工具侧逻辑 |
| 关系 | 可直接执行本地函数或调用 HTTP API | 可作为 Function Calling 后的工具连接层 |

- 少量内部工具：直接封装函数或 HTTP 调用通常足够。
- 多个 AI 应用共享工具、工具服务独立维护：可考虑 MCP。
- MCP 增加连接、部署、兼容和错误处理成本；审批、权限、校验和幂等仍需实现。
- 固定业务流程可直接用普通程序，不必交给模型选工具。

## 面试要点

Function Calling 解决模型如何提出工具调用，MCP 解决应用如何统一连接外部能力。是否使用 MCP，取决于工具复用和服务边界。

参考：[Function Calling](https://developers.openai.com/api/docs/guides/function-calling) · [MCP 架构](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2025-11-25/architecture/index.mdx)

# 第六课：Agent Loop

消息历史连接相邻步骤；模型提出下一步，Python负责执行边界。没有工具调用不等于业务任务已经验收成功。

```mermaid
flowchart TD
    start["用户问题<br/>工具说明"] --> ask["带上消息历史<br/>请求模型"]
    ask --> decision{"返回 tool_calls？"}
    decision -->|"没有"| final["展示回答或追问<br/>结束本轮任务"]
    decision -->|"有"| guard{"预算足够<br/>无重复调用？"}
    guard -->|"不满足"| stop["补充未执行结果<br/>停止，任务可能未完成"]
    guard -->|"满足"| execute["校验名称和参数<br/>通过 MCP 执行工具"]
    execute --> feedback["追加调用与工具结果<br/>更新消息历史"]
    feedback --> ask
```

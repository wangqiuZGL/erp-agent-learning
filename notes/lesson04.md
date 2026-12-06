# 第四课：最小 Function Calling

## 目标与链路

用户问库存 → 第一次模型调用返回 tool_calls → Python 校验并执行查询 → 追加工具结果 → 第二次模型调用生成回答。

模型调用真实 DeepSeek API，库存来自教学字典，不连接真实 ERP。

## 五个核心部分

1. **函数实现**：query_inventory 接收编码、返回模拟库存。模型无法直接执行 Python。
2. **工具 Schema**：tools 描述工具名称、用途、参数类型、必填项；不包含函数实现。
3. **调用解析**：从 message.tool_calls 读取函数名称和 arguments，后者是 JSON 字符串。
4. **执行与回填**：程序解析、校验参数，按白名单调用函数；用 role=tool 回填结果。
5. **再次调用模型**：带上原问题、assistant 工具调用消息及工具结果，生成自然语言回答。

## 关键写法

```python
arguments = json.loads(tool_call.function.arguments)
result = query_inventory(**arguments)
```

- json.loads：JSON 字符串 → Python 对象；解析成功后仍需检查对象类型和字段。
- **arguments：把字典展开成关键字参数；例如 {"part_code": "BP-001"} 展开为 part_code="BP-001"。
- 实际示例通过 execute_tool 先做名称白名单与参数校验；不能 eval 模型返回的文本。

```python
messages.append(message.model_dump(exclude_none=True))
messages.append({
    "role": "tool",
    "tool_call_id": tool_call.id,
    "content": json.dumps(result, ensure_ascii=False),
})
```

- model_dump：把 SDK 消息对象转换为字典，保留 assistant 消息中的 tool_calls。
- tool_call_id：把结果关联到某一次调用。多次调用同一个函数也需要分别匹配。
- json.dumps：Python 对象 → JSON 字符串，作为工具消息的 content。
- assistant 调用消息与对应的全部工具结果需要一起传回；不能只追加工具结果。

## tool_choice

| 设置 | 含义 | 本课用途 |
| --- | --- | --- |
| auto | 模型可以调用工具，也可以直接回答 | 第一次调用，观察模型是否需要查库存 |
| none | 不允许本次模型响应调用工具 | 第二次调用，只总结已有工具结果 |

本课只执行一轮工具调用，最多两次模型请求；for 循环处理同一条响应里的多个调用，不是任意多步 Agent Loop。后续第六课再加入循环、调用上限和结束条件。

## 模拟数据与边界

- BP-001：found=true，available_stock=30。
- BP-002：found=true，available_stock=0。
- BP-999：found=false，不返回虚构的库存数字。
- 缺少编码：预期先追问，不应猜测型号。
- 未知工具、非法 JSON、错误参数类型或额外参数：返回结构化 error，不执行函数。
- 本课关闭思考模式和流式输出，方便观察调用闭环；暂未合并到第三课网页。

## 面试简答

**Function Calling 最少需要几次模型请求？**

一次工具查询再让模型总结通常需要两次：先提出调用，执行后带结果再次请求。不需要工具时可以一次直接回答。

**Schema 合法是否代表业务参数正确？**

不代表。格式符合类型约束，仍可能是错误的型号或越权操作；程序需要继续校验业务规则和权限。

**为什么不能只看 message.content？**

工具调用存放在 tool_calls 中，content 可能为空。应先检查是否存在工具调用。

**为什么不直接 eval 模型输出？**

模型输出不能作为任意代码执行。应把工具名映射到允许的函数，再校验参数后调用。

## 运行

```powershell
.\.venv\Scripts\python.exe -X utf8 lessons\lesson04_function_calling.py
```

终端会依次展示用户问题、模型提出的调用、Python 执行结果和最终回答。参数与措辞可能随模型调用变化。

## 本课验证记录

- 真实模型调用：BP-001 返回模拟库存30件，BP-002 返回0件，BP-999 返回未找到；缺少编码时直接追问。
- 11项离线工具检查通过：包括编码规范化、零库存、未找到、未知工具，以及7种非法参数输入。
- 验证说明本次调用符合预期，不保证模型在任意措辞下都作出相同选择；正式评测将在后续课程补充。

参考：[DeepSeek 官方 Tool Calls 示例](https://api-docs.deepseek.com/guides/tool_calls/)

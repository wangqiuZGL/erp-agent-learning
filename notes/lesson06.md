# 第六课：从一轮工具调用到多步 Agent Loop

## 本课目标

用户提出“BP-001需要100件、7天内到货”，模型根据工具结果依次查库存、算缺口、查供应商，最后给建议。

沿用第五课Python3.11+和MCP环境，库存、报价全部是模拟数据；没有创建订单的工具。

## 第五课和第六课的区别

- 第五课：模型提出工具调用 → 执行 → 下一次请求 tool_choice=none，要求总结。
- 第六课：模型提出工具调用 → 执行 → 下一次仍用 tool_choice=auto，让模型决定是否继续调用。
- 继续的条件：本次响应存在 tool_calls，且程序允许执行。
- 停止的条件：模型没有提出工具调用；或程序因预算、重复调用、异常等停止。
- 模型返回最终消息可能是回答、追问或失败说明，不等于业务任务已经验证成功。

![Agent Loop流程图](../figures/lesson06-agent-loop.png)

[可编辑Mermaid图](../figures/lesson06-agent-loop.md)

## 先走一遍数据

| 模型请求 | 模型决定 | 程序执行后的结果 |
| --- | --- | --- |
| 第1次 | query_inventory(BP-001) | 模拟可用库存30件 |
| 第2次 | calculate_shortage(demand=100, available_stock=30) | purchase_quantity=70 |
| 第3次 | query_suppliers(BP-001, quantity=70, max_lead_days=7) | A满足，B超交期，C数量不足 |
| 第4次 | 不再请求工具，给出最终回答 | 推荐模拟供应商A，说明依据；没有下单 |

这是预期示例轨迹；真实模型的调用安排和措辞可能变化，程序不能只依靠提示词保证顺序。

## 为什么模型知道上一步结果

每轮都把messages重新发给模型，其中不断追加：

```text
system：行为要求和工具使用规则
user：需要100件，7天内到货
assistant：调用query_inventory
tool：库存30
assistant：调用calculate_shortage(100,30)
tool：缺口70
assistant：调用query_suppliers，数量70、交期7
tool：供应商比较结果
assistant：最终回答
```

消息历史是步骤之间的数据连接。模型API不会自动记住本地变量，也不应靠猜测填写下一步参数。

## 循环最小结构

下面是结构示意，完整代码在loop.py中加了计数和停止策略：

```python
for round_number in range(1, max_model_calls + 1):
    message = await ask_model(messages, tools)
    messages.append(message.model_dump(exclude_none=True))

    if not message.tool_calls:
        return message.content

    for call in message.tool_calls:
        result = await execute_tool(call)
        messages.append({
            "role": "tool",
            "tool_call_id": call.id,
            "content": json.dumps(result, ensure_ascii=False),
        })
```

- 外层for：多次请求模型。range(1,7)产生1到6，最多6次。
- 内层for：处理同一条模型响应中的多个工具调用。
- return：结束整个函数；不是只结束这一轮for。
- tool_choice=auto：允许模型在每轮选择工具或直接回答，不强制每轮使用工具。
- 一个模型响应可以请求多个工具，因此模型请求次数与工具调用次数分别统计。
- 本课执行多个工具时是逐个await，并没有实现并发执行。

## 三个工具的作用

- query_inventory：读取可用库存。
- calculate_shortage：执行 max(demand - available_stock, 0)，让程序完成确定性算术。
- query_suppliers：按采购数量和最大交期标注模拟供应商是否符合条件。

有数据依赖的调用不能靠猜测并列发出：先拿库存，才能计算缺口；先拿缺口，才能按数量查供应商。

本课在提示词与工具描述里要求该顺序，但还不是由程序强制的数据依赖图。第七课会引入状态和显式流程控制。

## 为什么不能一直while True

循环本身允许持续执行，但真实应用需要确定的停止边界：

| 控制 | 本课策略 |
| --- | --- |
| 模型请求预算 | 默认最多6次；最后一次若仍提出工具调用，不再开始新工具操作 |
| 工具尝试预算 | 默认最多8次；先检查整批数量，超额时整批不执行 |
| 重复调用 | 同工具、同JSON参数再次出现时停止；参数键排序后比较 |
| 总超时 | 任务180秒；单次模型请求45秒，MCP请求30秒 |
| 工具异常 | 回填结构化error，允许模型说明失败或选择其他参数；不盲目重试 |

严格来说可以使用while True加相同护栏；本课用有上限的for，让边界更直观。

工具校验失败也消耗尝试预算，避免持续输出非法参数绕过限制。重复检测只是教学用保守策略：业务上有合理重复读取或重试需求时，需要更细的规则。

预算拒绝时，为每个未执行调用补一条 executed=false 的工具结果，再停止，保持assistant调用与tool结果成对。达到上限是停止，不是任务完成。

## 代码怎么读

1. server.py：先看三个工具，理解输入与输出。
2. loop.py：看外层for、无工具时return、预算检查、执行与回填。
3. client.py：MCP连接与工具发现沿用第五课，再把模型调用函数和工具执行函数交给agent_loop。
4. test_loop.py：不使用真实模型，验证程序的预算、消息和停止行为。

新语法：

- @dataclass：为LoopResult生成初始化等常用方法，集中返回状态、回答和计数。
- set：保存已见过的调用指纹，便于检查重复。
- sort_keys=True：统一JSON字典键顺序，避免仅换键顺序逃过重复检查。
- zip(calls, keys)：把调用和对应指纹配对遍历。
- 函数作为参数：agent_loop接收ask_model、execute_tool；运行时传真实实现，测试时传脚本化替身。

## 运行

在仓库根目录执行，复用第五课环境和.env，无新依赖：

```powershell
.\.venv-mcp\Scripts\python.exe -X utf8 -m lessons.lesson06_agent_loop.client
# 库存足够，应无需采购
.\.venv-mcp\Scripts\python.exe -X utf8 -m lessons.lesson06_agent_loop.client "BP-001需要10件，7天内到货。先查库存并计算缺口，不需要采购就结束。"
# 降低模型请求预算，观察停止行为
.\.venv-mcp\Scripts\python.exe -X utf8 -m lessons.lesson06_agent_loop.client --max-model-calls 1
# 不调用模型、不消耗API额度的控制逻辑测试
.\.venv-mcp\Scripts\python.exe -X utf8 -m unittest lessons.lesson06_agent_loop.test_loop -v
```

`python -m`表示按模块路径运行，仓库根目录作为导入起点；这里用于复用第五课的Schema转换等辅助函数。

## 面试简答

**1. Agent Loop比一轮Function Calling多了什么？**

工具执行后继续让模型根据结果决定下一步，直到模型结束或程序护栏触发；Function Calling本身是每轮提出调用的机制。

**2. 为什么不把所有步骤写死？**

模型可根据结果选择路径，例如库存足够就跳过供应商查询。但固定、关键的业务规则仍适合显式代码或工作流约束。

**3. 多步Agent比固定工作流一定好吗？**

不一定。Agent适合路径不完全确定的任务；固定流程通常更可控、便于测试，模型多轮决策还增加延迟和费用。

**4. 如何防止Agent无限循环？**

同时限制模型请求、工具调用、时间和重复行为，异常时给出明确停止状态；不能只在提示词里要求“不要循环”。

**5. 一轮可以调用多个工具吗？是否应该并行？**

可以。独立只读查询可以考虑并行，有数据依赖或副作用的操作需要按顺序执行。本课逐个执行，重点是消息和循环控制。

**6. 为什么分别限制模型次数和工具次数？**

一次模型请求可能生成多个工具调用，两个计数限制不同资源。只有模型轮数限制，未必能限制工具调用总量。

**7. 为什么用工具算缺口，不让模型直接算？**

简单减法也可以由模型计算，但程序更确定、可测试。这里也用它展示上一步结果如何成为下一步工具参数。

**8. 模型不再调用工具，就代表成功了吗？**

不代表，可能是追问、失败说明或提前结束。业务完成需要额外验收，不能用“模型停了”替代结果正确性检查。

**9. 什么是ReAct，这里是不是ReAct？**

ReAct通常指交替推理、行动和观察的Agent范式。本课体现工具行动与结果观察的循环，但没有实现或展示完整的ReAct提示协议，也不要求输出模型内部思维过程。

## 本课验证记录

- 9项离线循环控制测试全部通过，覆盖多轮消息传递、多调用结果关联、直接回答、批量预算、最后一轮预算、跨轮/同轮重复、工具异常和非法上限。
- 默认真实模型运行：4次模型请求、3次工具调用；按30件库存算出70件缺口，再查询供应商并给出建议。
- 库存足够分支：3次模型请求、2次工具调用；缺口0，没有查询供应商。
- 无合格供应商分支：4次模型请求、3次工具调用；1天交期下明确说明暂无符合要求的方案。
- 上限分支：max_model_calls=1时，1次模型请求、0次工具执行，返回model_limit。
- Mermaid流程图已渲染并检查。上述实测记录反映本次输入，不代表所有措辞下都能保证正确任务路径。

参考：[DeepSeek工具调用](https://api-docs.deepseek.com/guides/tool_calls/)

# 第七课：AI规划任务，程序控制执行

## 本课解决什么问题

第六课在每轮让模型选择下一工具，提示词还给出了完整业务顺序。本课把计划显式化：AI先根据目标提出JSON计划，程序校验后再执行，日志分别标注AI和程序。

支持三类单零件任务：仅查库存、计算缺口、给采购建议。工具仍是第六课的三个只读MCP工具，数据全部模拟；AI的选择范围有限，不是任意业务的通用规划器。

## 图一：职责边界

![AI规划与程序控制](../figures/lesson07-responsibilities.png)

[可编辑图源](../figures/lesson07-responsibilities.md)

| 环节 | AI负责 | 程序负责 |
| --- | --- | --- |
| Planning | 从目标选择任务类型、步骤、用途和参数来源引用 | 提供工具目录、规则和已确认参数；校验计划 |
| Executing | 本课不在执行中继续调用AI | 绑定真实参数、调用MCP、控制分支和停止 |
| Review | 本课不使用AI打分 | 检查声明目标所需步骤、执行状态和结果规则 |
| Result | 本课不使用AI生成最终文案 | 根据已检查数据套用模板展示；符合条件的单一供应商中按最低价推荐 |

四个阶段是我们设计的Harness结构，不是LangGraph自带的自动规划功能。固定的是控制框架，框架内的工具计划来自AI；数据依赖仍由程序约束。

## AI究竟收到了什么

client.py中的planner()发起一次真实DeepSeek模型请求，输入包括：

- 自然语言目标，例如“只查库存，不要算缺口”。
- 已确认参数，例如part_code=BP-001、demand=100、max_lead_days=7。
- 从MCP发现的工具名称、用途和参数Schema。
- 允许的参数来源、三类目标的证据要求及Plan格式。

提示词不再直接指定所有目标都依次调用三个工具，而是要求选择最少必要步骤。AI仍受到工具目录和业务规则约束。

**本课没有做自然语言参数抽取。** 已确认参数来自命令行选项或展示出来的教学默认值；目标文本用来描述要做什么，修改型号、数量和交期请使用命令行选项，保持两者一致。

## AI输出什么

下面是一份“只计算缺口”的合法计划示意：

```json
{
  "objective": "shortage",
  "steps": [
    {
      "id": "stock",
      "tool": "query_inventory",
      "purpose": "确认可用库存",
      "arguments": {"part_code": "input.part_code"}
    },
    {
      "id": "gap",
      "tool": "calculate_shortage",
      "purpose": "计算采购缺口",
      "arguments": {
        "demand": "input.demand",
        "available_stock": "result.stock.available_stock"
      }
    }
  ]
}
```

- objective：AI选择的任务类型，不是程序已经核实的用户意图。
- id：AI给步骤起的标识，用来关联结果。
- purpose：一句公开任务用途，不是模型内部思维过程。
- arguments：参数来源引用，此时没有真实库存值，也没有执行工具。

本课用response_format={"type":"json_object"}让AI输出计划数据，不是让模型直接发tool_calls。JSON格式正确不代表计划正确，仍需Pydantic和业务规则检查。

## 图二：没有结果，怎么提前规划

![真实参数绑定](../figures/lesson07-data-binding.png)

[可编辑图源](../figures/lesson07-data-binding.md)

`result.stock.available_stock`是一串受限制的引用，不是Python表达式。意思是“等stock执行完，再取它返回的available_stock字段”。

```text
计划阶段：available_stock引用result.stock.available_stock
执行阶段：query_inventory返回30 → 程序将30填入calculate_shortage
计划阶段：quantity引用result.gap.purchase_quantity
执行阶段：calculate_shortage返回70 → 程序将70填入query_suppliers
```

resolve_arguments()通过字典取值绑定参数，不使用eval，不让AI猜库存和缺口。

## 程序强制检查哪些规则

- 计划是合法JSON，字段符合Plan/Step的Pydantic定义，禁止额外字段。
- 只允许已从MCP发现并列入本课白名单的工具；拒绝create_order等工具。
- 步骤ID不能重复；本课单零件场景同一工具不重复执行。
- 参数只能来自规定输入或此前对应工具的规定字段；拒绝直接猜测的"70"。
- 引用必须指向前面的步骤，拒绝向前引用、自引用和循环。
- 库存字段必须来自库存工具，采购数量必须来自缺口计算。
- 步数不能超过预算；声明procurement就必须包含库存、缺口、供应商三类证据。
- 执行后检查结果结构、缺口算术和供应商数量/交期符合情况。
- 型号未找到或工具失败时停止；缺口为0时跳过后续供应商查询。

这些是程序规则，不是“请模型自觉遵守”的提示词。程序检查的是AI声明的目标与执行条件；如果AI把用户意图分类错了，仅靠这些规则仍发现不了全部语义错误。

## LangGraph的四个概念

| 概念 | 本课含义 |
| --- | --- |
| State | 共享任务数据：目标、已确认参数、原始计划、结果、步骤位置、状态、审计轨迹 |
| Node | 读取State并返回更新的函数，例如planning、executing |
| Edge | 指定下一节点的连接；普通边固定转移，条件边由程序读取状态决定去向 |
| compile | 把定义好的图编译成可执行对象；之后用ainvoke执行 |

TypedDict用于说明State字典结构，不自动做运行时业务校验；Pydantic负责本课的输入/计划校验。节点返回局部更新，默认覆盖对应字段；审计列表由代码复制后追加。

```python
graph.add_edge("plan", "validate_plan")
graph.add_conditional_edges(
    "execute", after_execution,
    {"execute": "execute", "review": "review"},
)
```

after_execution由Python实现：还有步骤且状态正常就继续；否则进入Review。即使AI计划了3步，库存足够时程序也可以只执行2步。

本课没有接入Checkpointer，State只存在于这次运行中，尚不支持进程退出后的恢复。

## 与第六课的对照

- 第六课：每次工具结果都交回模型，由模型逐轮决定下一步。
- 第七课：一次模型请求先生成计划；程序按引用执行，不再逐步请求模型。
- 本课没有执行中自动重规划、失败自动重试或AI审查器；这些能力不是画了四个阶段就自动拥有。
- 采购建议所需三个工具的数据依赖很强，因此有效顺序受到约束。更换目标会选不同步骤，不代表每一种顺序都合理。

## 运行与阅读顺序

在仓库根目录安装新依赖并运行：

```powershell
.\.venv\Scripts\python.exe -m uv pip install --python .venv-mcp\Scripts\python.exe -r requirements-graph.txt
.\.venv-mcp\Scripts\python.exe -X utf8 -m lessons.lesson07_planning.client
.\.venv-mcp\Scripts\python.exe -X utf8 -m lessons.lesson07_planning.client "只查库存，不需要计算缺口，也不要查询供应商。"
.\.venv-mcp\Scripts\python.exe -X utf8 -m lessons.lesson07_planning.client "只计算采购缺口，不需要供应商报价。"
.\.venv-mcp\Scripts\python.exe -X utf8 -m lessons.lesson07_planning.client --demand 10
# 无真实模型调用的程序规则测试
.\.venv-mcp\Scripts\python.exe -X utf8 -m unittest lessons.lesson07_planning.test_workflow -v
```

阅读client.py的planner()，找到AI请求；再读policy.py的来源规则；最后读workflow.py的节点、分支和结果模板。

## 面试简答

**1. AI是怎么规划任务的？**

把目标、已确认上下文、工具说明和约束发给模型，让它提出结构化步骤与依赖；程序再检查可执行性。不是LangGraph自动生成计划。

**2. 为什么不能完全由AI控制执行？**

模型可能选错工具、猜参数或漏步骤。程序需要控制工具范围、数据来源、执行条件、预算和副作用边界。

**3. 固定阶段还能叫Agent吗？**

可以采用混合架构：程序固定控制框架，AI在边界内选择任务和步骤。但应如实说明自由度，本课是受约束的Plan-and-Execute，不能宣传为通用自主规划。

**4. LangGraph和大模型分别做什么？**

LangGraph组织状态与节点转移；模型负责具体的语言理解、分类或计划生成。普通节点也可以完全不调用模型。

**5. Plan-and-Execute与逐轮Agent Loop有什么取舍？**

先规划便于审查依赖、观察计划，执行中模型调用可以更少；逐轮决策更容易根据新结果调整。提前计划可能过时，需要明确何时停止或重规划。

**6. 有了JSON输出，为什么还要校验？**

合法JSON可能包含不存在的工具、猜测数值或错误依赖。格式、Schema和业务约束是不同层次。

**7. Review通过是否证明业务目标实现？**

不证明全部语义正确。本课Review检查AI声明目标和已定义规则；意图分类错误、规则覆盖不足或外部数据错误仍可能存在。

**8. Harness是什么？**

围绕模型的运行控制环境，例如状态、工具适配、计划校验、执行约束、审查和记录。本课用四阶段具体展示这些职责，不把它当作一个万能API。

## 验证记录

- 15项离线测试通过：计划范围、来源引用、真实结果绑定、跳步、步骤预算、异常与结果规则。测试中的规划器是脚本化替身，不算真实AI规划证据。
- 真实模型实测：仅库存生成1步，缺口生成2步，采购建议生成3步；各使用一次规划请求。
- 需求10件时，AI仍生成3步采购计划，程序在缺口为0后跳过供应商查询，只调用2次工具。
- 时序图和职责图使用Mermaid CLI渲染并检查。

参考：[LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api) · [DeepSeek JSON Output](https://api-docs.deepseek.com/guides/json_mode/)

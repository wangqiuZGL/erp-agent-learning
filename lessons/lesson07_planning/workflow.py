"""LangGraph负责固定阶段；AI生成业务计划；程序校验和调度计划中的步骤。"""

from typing import TypedDict

from jsonschema import validate
from langgraph.graph import END, START, StateGraph

from lessons.lesson07_planning.policy import Plan, UserInput, resolve_arguments, validate_plan, validate_result


class TaskState(TypedDict, total=False):
    goal: str
    inputs: dict
    raw_plan: str
    plan: dict
    cursor: int
    results: dict
    tool_calls: int
    status: str
    error: str
    audit: list
    review: dict
    answer: str


def event(state, phase, actor, detail):
    print(f"[{phase}/{actor}] {detail}")
    return [*state.get("audit", []), {"phase": phase, "actor": actor, "detail": detail}]


def build_graph(planner, call_tool, catalog, *, max_steps=6):
    if not 1 <= max_steps <= 6:
        raise ValueError("本课步骤上限必须在1到6之间。")
    available = {tool["name"]: tool for tool in catalog}

    async def planning(state):
        inputs = UserInput.model_validate(state["inputs"]).model_dump()
        raw = await planner(state["goal"], inputs, catalog)
        print("\nAI原始计划：\n", raw)
        return {
            "inputs": inputs, "raw_plan": raw, "status": "planning", "cursor": 0,
            "results": {}, "tool_calls": 0,
            "audit": event(state, "Planning", "AI", "根据目标、工具说明和约束提出JSON计划"),
        }

    def validate_proposal(state):
        try:
            plan = validate_plan(state["raw_plan"], set(available), max_steps)
        except ValueError as exc:
            return {
                "status": "invalid_plan", "error": str(exc),
                "audit": event(state, "Planning", "程序", "拒绝计划：" + str(exc)),
            }
        return {
            "plan": plan.model_dump(), "status": "running",
            "audit": event(state, "Planning", "程序", f"通过格式、白名单、来源和依赖检查；AI声明目标={plan.objective}"),
        }

    async def executing(state):
        plan = Plan.model_validate(state["plan"])
        step = plan.steps[state["cursor"]]
        count = state["tool_calls"]
        try:
            args = resolve_arguments(step, state["inputs"], state["results"])
            schema = {**available[step.tool]["inputSchema"], "additionalProperties": False}
            validate(args, schema)
            audit = event(state, "Executing", "程序", f"{step.id}: {step.tool}，由已确认输入/工具结果绑定参数 {args}")
            count += 1
            data = await call_tool(step.tool, args)
            validate_result(step.tool, args, data)
        except Exception as exc:
            return {
                "status": "blocked", "error": f"{step.id}执行或结果校验失败：{type(exc).__name__}",
                "tool_calls": count,
                "audit": event(state, "Executing", "程序", f"停止于{step.id}，不执行后续步骤"),
            }
        results = {**state["results"], step.id: data}
        status = "running"
        error = ""
        if step.tool == "query_inventory" and data["found"] is False:
            status, error = "blocked", "未找到该型号，不能把未找到当作库存0。"
        elif step.tool == "calculate_shortage" and data["purchase_quantity"] == 0:
            status = "no_purchase"  # 程序分支：即使计划里还有供应商查询，也不执行。
            audit.append({"phase": "Executing", "actor": "程序", "detail": "缺口为0，跳过后续供应商查询"})
            print("[Executing/程序] 缺口为0，跳过后续供应商查询")
        return {
            "results": results, "cursor": state["cursor"] + 1,
            "tool_calls": count, "status": status, "error": error, "audit": audit,
        }

    def review(state):
        # 检查程序定义的完成条件；不是大模型打分，也不是现实业务真实性证明。
        completed = state["status"] == "running" and state["cursor"] == len(state["plan"]["steps"])
        valid_shortcut = state["status"] == "no_purchase" and any(
            result.get("purchase_quantity") == 0 for result in state["results"].values()
        )
        passed = completed or valid_shortcut
        return {
            "status": "plan_completed" if completed else state["status"],
            "review": {
                "passed": passed,
                "scope": "检查AI声明的目标所需步骤和执行结果；不证明AI已正确理解自然语言目标。",
            },
            "audit": event(state, "Review", "程序", "计划执行检查通过" if passed else "检查未通过，保留失败状态"),
        }

    def result(state):
        lines = ["数据来源：模拟库存和报价。", f"状态：{state['status']}；实际工具调用{state['tool_calls']}次。"]
        if not state["review"]["passed"]:
            lines.append("未完成：" + state.get("error", "执行不完整。"))
        else:
            by_tool = {
                step["tool"]: state["results"][step["id"]]
                for step in state["plan"]["steps"] if step["id"] in state["results"]
            }
            stock = by_tool.get("query_inventory")
            if stock:
                lines.append(f"{stock['part_code']}可用库存：{stock['available_stock']}件。")
            shortage = by_tool.get("calculate_shortage")
            if shortage:
                lines.append(f"采购缺口：{shortage['purchase_quantity']}件。")
            if state["status"] == "no_purchase":
                lines.append("库存足够，程序跳过了供应商查询。")
            suppliers = by_tool.get("query_suppliers")
            if suppliers:
                candidates = [row for row in suppliers["suppliers"] if row["eligible"]]
                if candidates:
                    chosen = min(candidates, key=lambda row: row["unit_price"])
                    lines.append(f"按程序的单一供应商最低价规则推荐：{chosen['name']}，{chosen['unit_price']}元/件，{chosen['lead_days']}天。")
                else:
                    lines.append("没有同时满足数量与交期的供应商。")
        lines.append("未创建订单。本次结果由程序模板整理；AI负责提出计划。")
        return {"answer": "\n".join(lines), "audit": event(state, "Result", "程序", "根据已检查结果生成展示文本")}

    def after_validation(state):
        return "execute" if state["status"] == "running" else "review"

    def after_execution(state):
        more = state["status"] == "running" and state["cursor"] < len(state["plan"]["steps"])
        return "execute" if more else "review"

    graph = StateGraph(TaskState)
    graph.add_node("plan", planning)
    graph.add_node("validate_plan", validate_proposal)
    graph.add_node("execute", executing)
    graph.add_node("review", review)
    graph.add_node("result", result)
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "validate_plan")
    graph.add_conditional_edges("validate_plan", after_validation, {"execute": "execute", "review": "review"})
    graph.add_conditional_edges("execute", after_execution, {"execute": "execute", "review": "review"})
    graph.add_edge("review", "result")
    graph.add_edge("result", END)
    return graph.compile()

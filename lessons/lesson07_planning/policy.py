"""程序控制的规则：计划格式、工具范围、参数来源和依赖关系。"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class UserInput(BaseModel):
    """本课通过命令行提供的已确认参数，不由AI猜测或改写。"""
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    part_code: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{0,63}$")
    demand: int = Field(ge=1, le=1_000_000)
    max_lead_days: int = Field(ge=1, le=365)


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,31}$")
    tool: str
    purpose: str = Field(min_length=1, max_length=100)
    arguments: dict[str, str]  # 只允许来源表达式，不允许AI直接填写库存等数值。


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    objective: Literal["inventory", "shortage", "procurement"]
    steps: list[Step] = Field(min_length=1, max_length=6)


# 声明目标至少需要哪些证据；这里检查集合，不直接生成工具调用顺序。
REQUIRED_TOOLS = {
    "inventory": {"query_inventory"},
    "shortage": {"query_inventory", "calculate_shortage"},
    "procurement": {"query_inventory", "calculate_shortage", "query_suppliers"},
}

# 参数来源白名单：input来自已确认参数；result来自先前真实工具执行结果。
SOURCE_RULES = {
    "query_inventory": {"part_code": ("input", "part_code")},
    "calculate_shortage": {
        "demand": ("input", "demand"),
        "available_stock": ("result", "query_inventory", "available_stock"),
    },
    "query_suppliers": {
        "part_code": ("input", "part_code"),
        "quantity": ("result", "calculate_shortage", "purchase_quantity"),
        "max_lead_days": ("input", "max_lead_days"),
    },
}


def validate_plan(raw: str, discovered_names: set[str], max_steps=6) -> Plan:
    plan = Plan.model_validate_json(raw)
    if len(plan.steps) > max_steps:
        raise ValueError("计划超过本次步骤预算。")
    seen = {}
    tools_seen = set()
    for step in plan.steps:
        if step.id in seen or step.tool in tools_seen:
            raise ValueError("单零件示例不接受重复步骤ID或重复工具。")
        if step.tool not in discovered_names or step.tool not in SOURCE_RULES:
            raise ValueError("计划包含未发现或未获准的工具。")
        rules = SOURCE_RULES[step.tool]
        if set(step.arguments) != set(rules):
            raise ValueError("工具参数字段不完整或包含额外字段。")
        for parameter, rule in rules.items():
            parts = step.arguments[parameter].split(".")
            if rule[0] == "input":
                if parts != list(rule):
                    raise ValueError("参数必须引用指定的已确认输入。")
            else:
                if len(parts) != 3 or parts[0] != "result" or parts[1] not in seen:
                    raise ValueError("结果引用必须指向此前步骤，不能向前引用或形成循环。")
                if seen[parts[1]].tool != rule[1] or parts[2] != rule[2]:
                    raise ValueError("结果必须来自指定类型工具的指定字段。")
        seen[step.id] = step
        tools_seen.add(step.tool)
    if tools_seen != REQUIRED_TOOLS[plan.objective]:
        raise ValueError("计划步骤与AI声明的目标不匹配。")
    return plan


def resolve_arguments(step: Step, inputs: dict, results: dict) -> dict:
    """用程序读取真实值；不调用模型，不执行表达式或eval。"""
    arguments = {}
    for name, source in step.arguments.items():
        parts = source.split(".")
        arguments[name] = inputs[parts[1]] if parts[0] == "input" else results[parts[1]][parts[2]]
    return arguments


def validate_result(name: str, args: dict, data: dict) -> None:
    """校验本课已知工具的结果结构与可计算规则，不宣称验证现实数据真实性。"""
    if not isinstance(data, dict) or "error" in data:
        raise ValueError("工具返回错误或不是字典。")
    if name == "query_inventory":
        if data.get("source") != "mock" or data.get("part_code") != args["part_code"]:
            raise ValueError("库存来源或型号不匹配。")
        if type(data.get("found")) is not bool:
            raise ValueError("库存found字段不合法。")
        if data["found"] and (type(data.get("available_stock")) is not int or data["available_stock"] < 0):
            raise ValueError("可用库存必须是非负整数。")
    elif name == "calculate_shortage":
        if (
            data.get("demand") != args["demand"]
            or data.get("available_stock") != args["available_stock"]
            or type(data.get("purchase_quantity")) is not int
            or data["purchase_quantity"] != max(args["demand"] - args["available_stock"], 0)
        ):
            raise ValueError("缺口计算结果与输入不一致。")
    elif name == "query_suppliers":
        if (
            data.get("source") != "mock" or data.get("part_code") != args["part_code"]
            or data.get("quantity") != args["quantity"] or data.get("max_lead_days") != args["max_lead_days"]
            or data.get("found") is not True or not isinstance(data.get("suppliers"), list)
        ):
            raise ValueError("供应商结果与查询条件不一致。")
        for row in data["suppliers"]:
            if not isinstance(row, dict) or not isinstance(row.get("name"), str):
                raise ValueError("供应商信息不合法。")
            for field in ["unit_price", "lead_days", "available_quantity"]:
                if type(row.get(field)) is not int or row[field] < 0:
                    raise ValueError("供应商数值字段不合法。")
            expected = row["available_quantity"] >= args["quantity"] and row["lead_days"] <= args["max_lead_days"]
            if type(row.get("eligible")) is not bool or row["eligible"] != expected:
                raise ValueError("供应商符合情况与数量、交期不一致。")

"""用脚本化计划验证程序边界，不调用模型、不把替身当作模型规划能力证据。"""

import contextlib
import io
import json
import unittest

from lessons.lesson06_agent_loop import server
from lessons.lesson07_planning.workflow import build_graph


INPUTS = {"part_code": "BP-001", "demand": 100, "max_lead_days": 7}
FUNCTIONS = {
    "query_inventory": server.query_inventory,
    "calculate_shortage": server.calculate_shortage,
    "query_suppliers": server.query_suppliers,
}
CATALOG = [
    {"name": "query_inventory", "inputSchema": {"type": "object", "properties": {"part_code": {"type": "string"}}, "required": ["part_code"]}},
    {"name": "calculate_shortage", "inputSchema": {"type": "object", "properties": {"demand": {"type": "integer"}, "available_stock": {"type": "integer"}}, "required": ["demand", "available_stock"]}},
    {"name": "query_suppliers", "inputSchema": {"type": "object", "properties": {"part_code": {"type": "string"}, "quantity": {"type": "integer"}, "max_lead_days": {"type": "integer"}}, "required": ["part_code", "quantity", "max_lead_days"]}},
]


def proposal(objective="procurement"):
    steps = [
        {"id": "stock", "tool": "query_inventory", "purpose": "查库存", "arguments": {"part_code": "input.part_code"}},
        {"id": "gap", "tool": "calculate_shortage", "purpose": "算缺口", "arguments": {"demand": "input.demand", "available_stock": "result.stock.available_stock"}},
        {"id": "quotes", "tool": "query_suppliers", "purpose": "查报价", "arguments": {"part_code": "input.part_code", "quantity": "result.gap.purchase_quantity", "max_lead_days": "input.max_lead_days"}},
    ]
    count = {"inventory": 1, "shortage": 2, "procurement": 3}[objective]
    return {"objective": objective, "steps": steps[:count]}


class WorkflowTests(unittest.IsolatedAsyncioTestCase):
    async def invoke_plan(self, plan, inputs=None, override=None, max_steps=6):
        calls = []
        planning_calls = []

        async def planner(goal, confirmed, tools):
            planning_calls.append(goal)
            return plan if isinstance(plan, str) else json.dumps(plan, ensure_ascii=False)

        async def execute(name, args):
            calls.append((name, dict(args)))
            if override:
                return override(name, args)
            return FUNCTIONS[name](**args)

        with contextlib.redirect_stdout(io.StringIO()):
            graph = build_graph(planner, execute, CATALOG, max_steps=max_steps)
            result = await graph.ainvoke({
                "goal": "测试目标", "inputs": inputs or INPUTS, "audit": [],
            }, config={"recursion_limit": 20})
        self.assertEqual(len(planning_calls), 1)
        return result, calls

    async def test_plan_executes_with_real_result_bindings(self):
        result, calls = await self.invoke_plan(proposal())
        self.assertEqual(result["status"], "plan_completed")
        self.assertTrue(result["review"]["passed"])
        self.assertEqual(calls[1], ("calculate_shortage", {"demand": 100, "available_stock": 30}))
        self.assertEqual(calls[2][1]["quantity"], 70)
        self.assertIn("供应商A", result["answer"])

    async def test_inventory_plan_uses_one_tool(self):
        result, calls = await self.invoke_plan(proposal("inventory"))
        self.assertEqual([name for name, args in calls], ["query_inventory"])
        self.assertEqual(result["tool_calls"], 1)

    async def test_shortage_plan_does_not_query_suppliers(self):
        result, calls = await self.invoke_plan(proposal("shortage"))
        self.assertEqual(result["status"], "plan_completed")
        self.assertEqual(len(calls), 2)

    async def test_zero_gap_program_skips_remaining_plan(self):
        result, calls = await self.invoke_plan(proposal(), {**INPUTS, "demand": 10})
        self.assertEqual(result["status"], "no_purchase")
        self.assertEqual(len(calls), 2)
        self.assertTrue(result["review"]["passed"])

    async def test_unknown_part_blocks_calculation(self):
        result, calls = await self.invoke_plan(proposal(), {**INPUTS, "part_code": "BP-999"})
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(len(calls), 1)
        self.assertFalse(result["review"]["passed"])

    async def test_literal_guessed_quantity_rejected(self):
        plan = proposal()
        plan["steps"][2]["arguments"]["quantity"] = "70"
        result, calls = await self.invoke_plan(plan)
        self.assertEqual(result["status"], "invalid_plan")
        self.assertEqual(calls, [])

    async def test_forward_reference_rejected(self):
        plan = proposal()
        plan["steps"][0], plan["steps"][1] = plan["steps"][1], plan["steps"][0]
        result, calls = await self.invoke_plan(plan)
        self.assertEqual(result["status"], "invalid_plan")
        self.assertEqual(calls, [])

    async def test_wrong_result_field_rejected(self):
        plan = proposal()
        plan["steps"][1]["arguments"]["available_stock"] = "result.stock.unit"
        result, calls = await self.invoke_plan(plan)
        self.assertEqual(result["status"], "invalid_plan")
        self.assertEqual(calls, [])

    async def test_unknown_tool_rejected(self):
        plan = proposal("inventory")
        plan["steps"][0]["tool"] = "create_order"
        result, calls = await self.invoke_plan(plan)
        self.assertEqual(result["status"], "invalid_plan")
        self.assertEqual(calls, [])

    async def test_declared_goal_requires_matching_evidence(self):
        plan = proposal()
        plan["steps"].pop()
        result, calls = await self.invoke_plan(plan)
        self.assertEqual(result["status"], "invalid_plan")
        self.assertEqual(calls, [])

    async def test_budget_rejects_before_execution(self):
        result, calls = await self.invoke_plan(proposal(), max_steps=2)
        self.assertEqual(result["status"], "invalid_plan")
        self.assertEqual(calls, [])

    async def test_tool_exception_stops_following_steps(self):
        def failing(name, args):
            raise RuntimeError("simulated failure")
        result, calls = await self.invoke_plan(proposal(), override=failing)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(len(calls), 1)
        self.assertFalse(result["review"]["passed"])

    async def test_wrong_shortage_result_rejected(self):
        def wrong_gap(name, args):
            return {"demand": args["demand"], "available_stock": args["available_stock"], "purchase_quantity": 999} if name == "calculate_shortage" else FUNCTIONS[name](**args)
        result, calls = await self.invoke_plan(proposal(), override=wrong_gap)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(len(calls), 2)

    async def test_invalid_json_plan_has_no_side_effects(self):
        result, calls = await self.invoke_plan("not json")
        self.assertEqual(result["status"], "invalid_plan")
        self.assertEqual(calls, [])

    async def test_no_eligible_supplier_is_valid_query_result(self):
        result, calls = await self.invoke_plan(proposal(), {**INPUTS, "max_lead_days": 1})
        self.assertEqual(result["status"], "plan_completed")
        self.assertIn("没有同时满足数量与交期", result["answer"])


if __name__ == "__main__":
    unittest.main()

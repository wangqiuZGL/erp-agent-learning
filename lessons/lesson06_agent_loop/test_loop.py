"""不调用模型的循环控制测试：验证预算、消息关联、失败和重复调用。"""

import json
import unittest

from openai.types.chat import ChatCompletionMessage

from lessons.lesson06_agent_loop.loop import agent_loop


def calls(*items):
    return ChatCompletionMessage(role="assistant", content=None, tool_calls=[
        {"id": call_id, "type": "function", "function": {"name": name, "arguments": arguments}}
        for call_id, name, arguments in items
    ])


def answer(text="完成"):
    return ChatCompletionMessage(role="assistant", content=text)


class LoopTests(unittest.IsolatedAsyncioTestCase):
    async def drive(self, responses, *, fail=False, **limits):
        executed = []
        history_seen = []

        async def ask(messages, tools):
            history_seen.append([dict(message) for message in messages])
            return responses.pop(0)

        async def execute(call):
            executed.append(call.id)
            if fail:
                raise RuntimeError("simulated failure")
            return {"ok": True, "call_id": call.id}

        result = await agent_loop(
            [{"role": "user", "content": "测试"}], [], ask, execute, **limits,
        )
        return result, executed, history_seen

    async def test_multiple_rounds_receive_previous_results(self):
        result, executed, seen = await self.drive([
            calls(("a", "query_inventory", '{"part_code":"BP-001"}')),
            calls(("b", "calculate_shortage", '{"demand":100,"available_stock":30}')),
            answer(),
        ])
        self.assertEqual((result.status, result.model_calls, result.tool_calls), ("final_answer", 3, 2))
        self.assertEqual(executed, ["a", "b"])
        self.assertEqual(seen[1][-1]["tool_call_id"], "a")
        self.assertEqual(seen[2][-1]["tool_call_id"], "b")

    async def test_same_round_multiple_calls_each_have_result(self):
        result, executed, seen = await self.drive([
            calls(("a", "query_inventory", '{"part_code":"BP-001"}'),
                  ("b", "query_inventory", '{"part_code":"BP-002"}')),
            answer(),
        ])
        self.assertEqual((result.model_calls, result.tool_calls), (2, 2))
        self.assertEqual(executed, ["a", "b"])
        self.assertEqual([m["tool_call_id"] for m in seen[1] if m["role"] == "tool"], ["a", "b"])

    async def test_direct_answer_does_not_execute_tools(self):
        result, executed, _ = await self.drive([answer("请补充型号")], max_model_calls=1)
        self.assertEqual(result.answer, "请补充型号")
        self.assertEqual(executed, [])

    async def test_tool_budget_rejects_whole_batch(self):
        result, executed, _ = await self.drive([
            calls(("a", "one", '{}'), ("b", "two", '{}')),
        ], max_tool_calls=1)
        self.assertEqual(result.status, "tool_limit")
        self.assertEqual(executed, [])
        skipped = [json.loads(m["content"]) for m in result.messages if m["role"] == "tool"]
        self.assertEqual(len(skipped), 2)
        self.assertTrue(all(m["executed"] is False for m in skipped))

    async def test_last_model_round_does_not_start_new_tools(self):
        result, executed, _ = await self.drive([calls(("a", "one", '{}'))], max_model_calls=1)
        self.assertEqual((result.status, result.model_calls, result.tool_calls), ("model_limit", 1, 0))
        self.assertEqual(executed, [])

    async def test_repeated_args_ignore_json_key_order(self):
        result, executed, _ = await self.drive([
            calls(("a", "one", '{"x":1,"y":2}')),
            calls(("b", "one", '{ "y":2, "x":1 }')),
        ])
        self.assertEqual(result.status, "repeated_call")
        self.assertEqual(executed, ["a"])

    async def test_error_returned_to_model_and_consumes_budget(self):
        result, executed, seen = await self.drive([calls(("a", "one", '{}')), answer("查询失败")], fail=True)
        self.assertEqual(result.tool_calls, 1)
        self.assertEqual(json.loads(seen[1][-1]["content"])["error"], "tool_execution_failed")
        self.assertEqual(result.answer, "查询失败")

    async def test_duplicate_in_one_batch_not_executed(self):
        result, executed, _ = await self.drive([calls(("a", "one", '{}'), ("b", "one", '{}'))])
        self.assertEqual(result.status, "repeated_call")
        self.assertEqual(executed, [])

    async def test_invalid_budget_rejected(self):
        with self.assertRaises(ValueError):
            await self.drive([], max_model_calls=0)
        with self.assertRaises(ValueError):
            await self.drive([], max_tool_calls=-1)


if __name__ == "__main__":
    unittest.main()

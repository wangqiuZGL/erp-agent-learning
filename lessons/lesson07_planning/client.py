"""第七课：AI提出计划，LangGraph与Python规则控制执行。"""

import argparse
import asyncio
import json
import os
import sys
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from openai import AsyncOpenAI

from lessons.lesson05_mcp.client import result_data
from lessons.lesson07_planning.policy import Plan, REQUIRED_TOOLS, SOURCE_RULES, UserInput
from lessons.lesson07_planning.workflow import build_graph


ROOT = Path(__file__).resolve().parents[2]
PLANNER_PROMPT = """你是受约束的任务规划器。只输出一个符合Schema的json对象，不执行工具，不编造库存、报价或缺口。
根据用户目标选择objective：inventory仅查库存；shortage查库存并计算缺口；procurement给采购建议。
选择该目标所需的最少步骤，不要无论什么问题都使用全部工具。根据参数来源和数据依赖安排步骤。
每步包含id、tool、purpose和arguments。purpose是一句公开的任务用途，不要输出内部思维过程。
arguments的值只能是来源表达式：input.字段，或result.先前步骤id.字段。禁止直接填数值或猜测结果。
例如库存步骤：{"id":"stock","tool":"query_inventory","purpose":"确认可用库存","arguments":{"part_code":"input.part_code"}}。
工具范围、来源规则和目标证据要求由程序给定，不能修改。完整计划必须符合这些限制。
"""


async def run(goal, inputs, max_steps=6):
    load_dotenv(ROOT / ".env")
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError("请在仓库根目录.env中配置DEEPSEEK_API_KEY。")
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "lessons/lesson06_agent_loop/server.py")],
        env={"PYTHONIOENCODING": "utf-8"},
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=30)) as session:
            await session.initialize()
            catalog = [tool.model_dump(exclude_none=True) for tool in (await session.list_tools()).tools]
            async with AsyncOpenAI(
                api_key=api_key, base_url=os.getenv("LLM_BASE_URL", "https://api.deepseek.com"),
                timeout=60.0, max_retries=0,
            ) as llm:
                async def planner(user_goal, confirmed_inputs, tools):
                    response = await llm.chat.completions.create(
                        model=os.getenv("LLM_MODEL", "deepseek-flash"),
                        messages=[
                            {"role": "system", "content": PLANNER_PROMPT},
                            {"role": "user", "content": json.dumps({
                                "goal": user_goal, "confirmed_inputs": confirmed_inputs,
                                "tools": tools, "source_rules": SOURCE_RULES,
                                "required_tools": {key: sorted(value) for key, value in REQUIRED_TOOLS.items()},
                                "plan_schema": Plan.model_json_schema(), "max_steps": max_steps,
                            }, ensure_ascii=False)},
                        ],
                        response_format={"type": "json_object"},
                        max_tokens=1600, stream=False,
                        extra_body={"thinking": {"type": "disabled"}},
                    )
                    if response.choices[0].finish_reason == "length":
                        raise RuntimeError("计划被截断，未执行任何工具。")
                    return response.choices[0].message.content or ""

                async def execute(name, args):
                    return result_data(await session.call_tool(name, args))

                graph = build_graph(planner, execute, catalog, max_steps=max_steps)
                print("用户目标：", goal)
                print("已确认参数（命令行或教学默认值，不由AI提取）：", inputs.model_dump())
                state = await graph.ainvoke({
                    "goal": goal, "inputs": inputs.model_dump(), "audit": [],
                }, config={"recursion_limit": 20})
                print("\n" + state["answer"])
                return state


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("goal", nargs="?", default="请根据库存和供应商报价，给我采购建议。")
    parser.add_argument("--part-code", default="BP-001")
    parser.add_argument("--demand", type=int, default=100)
    parser.add_argument("--max-lead-days", type=int, default=7)
    parser.add_argument("--max-steps", type=int, default=6)
    args = parser.parse_args()
    inputs = UserInput(part_code=args.part_code, demand=args.demand, max_lead_days=args.max_lead_days)
    try:
        asyncio.run(asyncio.wait_for(run(args.goal, inputs, args.max_steps), timeout=180))
    except TimeoutError:
        raise SystemExit("任务超时，已停止；没有自动重试或执行写操作。")

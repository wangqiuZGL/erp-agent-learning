"""第六课：通过MCP工具完成多步Agent Loop，默认不操作真实ERP。"""

import argparse
import asyncio
import json
import os
import sys
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from jsonschema import ValidationError, validate
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from openai import AsyncOpenAI

from lessons.lesson05_mcp.client import result_data, to_model_tool
from lessons.lesson06_agent_loop.loop import agent_loop


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_QUESTION = "我需要BP-001共100件，要求7天内到货。先查库存，再算采购缺口，按缺口查询供应商并比较报价，给出建议，不要下单。"
SYSTEM_PROMPT = (
    "你是采购助手，所有库存和报价均为模拟数据，回答须明确说明。"
    "库存、供应商必须通过工具查询；缺少型号、需求数量或交期时先追问，不猜参数。"
    "先query_inventory取得库存，再calculate_shortage计算缺口，再query_suppliers查报价。"
    "后续调用的参数必须使用此前真实工具结果，不能猜库存或缺口，不要把有数据依赖的步骤放在同一轮。"
    "found=false表示未找到，不等于库存0；缺口为0就无需采购；没有eligible供应商时说明暂无符合条件的方案。"
    "工具error表示未取得对应结果，不得编造；无法继续时说明原因。"
    "这些工具均为只读，没有下单能力，不要声称创建了订单。最终回答说明缺口、报价与推荐依据。"
)


async def run(question, max_model_calls=6, max_tool_calls=8):
    if max_model_calls < 1 or max_tool_calls < 0:
        raise ValueError("模型请求上限至少1，工具调用上限不能小于0。")
    load_dotenv(ROOT / ".env")
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError("请在仓库根目录.env中配置DEEPSEEK_API_KEY。")
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(Path(__file__).with_name("server.py"))],
        env={"PYTHONIOENCODING": "utf-8"},
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=30)) as session:
            await session.initialize()
            tools = [to_model_tool(tool) for tool in (await session.list_tools()).tools]
            allowed = {tool["function"]["name"]: tool for tool in tools}
            if not allowed:
                raise RuntimeError("MCP服务端没有工具。")
            print("用户：", question)
            print("发现工具：", ", ".join(allowed))

            async def execute(call):
                name = call.function.name
                if name not in allowed:
                    return {"error": "unknown_tool"}
                try:
                    arguments = json.loads(call.function.arguments)
                    validate(arguments, allowed[name]["function"]["parameters"])
                except (json.JSONDecodeError, TypeError, ValidationError):
                    return {"error": "invalid_arguments"}
                return result_data(await session.call_tool(name, arguments))

            async with AsyncOpenAI(
                api_key=api_key,
                base_url=os.getenv("LLM_BASE_URL", "https://api.deepseek.com"),
                timeout=45.0, max_retries=0,
            ) as llm:
                async def ask(messages, model_tools):
                    response = await llm.chat.completions.create(
                        model=os.getenv("LLM_MODEL", "deepseek-flash"),
                        messages=messages, tools=model_tools, tool_choice="auto",
                        stream=False, max_tokens=1000,
                        extra_body={"thinking": {"type": "disabled"}},
                    )
                    choice = response.choices[0]
                    if choice.finish_reason == "length":
                        raise RuntimeError("模型响应被截断，未执行该响应里的工具调用。")
                    return choice.message

                messages = [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": question},
                ]
                result = await agent_loop(
                    messages, tools, ask, execute,
                    max_model_calls=max_model_calls, max_tool_calls=max_tool_calls,
                )
                print("\n最终状态：", result.status)
                print(f"模型请求{result.model_calls}次，工具尝试{result.tool_calls}次")
                print(result.answer)
                return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?", default=DEFAULT_QUESTION)
    parser.add_argument("--max-model-calls", type=int, default=6)
    parser.add_argument("--max-tool-calls", type=int, default=8)
    args = parser.parse_args()
    try:
        asyncio.run(asyncio.wait_for(run(args.question, args.max_model_calls, args.max_tool_calls), timeout=180))
    except TimeoutError:
        raise SystemExit("任务已因180秒总超时而停止；本课没有自动重试。")

"""MCP 客户端 + 模型调用：先发现工具，再由模型选择并通过 MCP 执行。"""

import argparse
import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from jsonschema import ValidationError, validate
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client
from openai import AsyncOpenAI


ROOT = Path(__file__).resolve().parents[2]


@asynccontextmanager
async def connect(url=None):
    if url:
        # 进阶模式：连接已经启动的 HTTP MCP Server。
        async with streamable_http_client(url) as (read, write, _):
            async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=30)) as session:
                await session.initialize()
                yield session
    else:
        params = StdioServerParameters(
            command=sys.executable,  # 使用同一个 Python 环境启动 Server。
            args=[str(Path(__file__).with_name("server.py"))],
            env={"PYTHONIOENCODING": "utf-8"},
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=30)) as session:
                await session.initialize()  # 连接初始化与能力协商，不是调用模型。
                yield session


def to_model_tool(tool) -> dict:
    """把 MCP 的工具描述转换成模型 Chat Completions 所需格式。"""
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description or "",
            # 额外字段不传给服务端，这是本客户端的保守限制。
            "parameters": {**tool.inputSchema, "additionalProperties": False},
        },
    }


def result_data(result) -> dict:
    if result.isError:
        return {"error": "mcp_tool_error", "message": "工具执行失败，请检查零件编码和参数。"}
    if result.structuredContent is not None:
        return result.structuredContent
    # 兼容只有文本内容的工具；本课服务端返回结构化字典。
    return {"text": "\n".join(item.text for item in result.content if item.type == "text")}


async def execute_mcp_tool(session, tool_call, allowed_tools) -> dict:
    name = tool_call.function.name
    if name not in allowed_tools:
        return {"error": "unknown_tool", "message": "工具不在本次发现的工具列表中。"}
    try:
        arguments = json.loads(tool_call.function.arguments)
        validate(arguments, allowed_tools[name]["function"]["parameters"])
    except (json.JSONDecodeError, TypeError, ValidationError):
        return {"error": "invalid_arguments", "message": "参数不符合已发现的工具Schema。"}
    print("[4] MCP调用：", name, json.dumps(arguments, ensure_ascii=False))
    # 与第四课的区别：这里发 MCP 请求，不直接调用本地库存函数。
    result = await session.call_tool(name, arguments)
    return result_data(result)


async def ask_model(llm, messages, tools, tool_choice):
    response = await llm.chat.completions.create(
        model=os.getenv("LLM_MODEL", "deepseek-flash"),
        messages=messages, tools=tools, tool_choice=tool_choice,
        stream=False, max_tokens=512,
        extra_body={"thinking": {"type": "disabled"}},
    )
    if response.choices[0].finish_reason == "length":
        raise RuntimeError("模型输出被截断，未继续执行。")
    return response.choices[0].message


async def run(question, inspect_only=False, url=None):
    # 整个连接/任务限时120秒；退出上下文时清理会话和本地Server子进程。
    async with connect(url) as session:
        print("[1] MCP连接已初始化：", url or "stdio 本地子进程")
        discovered = await session.list_tools()
        tools = [to_model_tool(tool) for tool in discovered.tools]
        if not tools:
            raise RuntimeError("服务端没有提供工具。")
        allowed = {tool["function"]["name"]: tool for tool in tools}
        print("[2] 发现工具：", ", ".join(allowed))

        if inspect_only:
            print("工具说明：", json.dumps(tools, ensure_ascii=False, indent=2))
            # 这是程序主动检查协议，不是模型选工具，也不需要API Key。
            result = await session.call_tool("query_inventory", {"part_code": "BP-001"})
            print("MCP直接检查结果：", json.dumps(result_data(result), ensure_ascii=False))
            return

        load_dotenv(ROOT / ".env")
        api_key = os.getenv("DEEPSEEK_API_KEY")
        if not api_key:
            raise RuntimeError("请在仓库根目录.env中配置DEEPSEEK_API_KEY，或先用--inspect。")
        messages = [
            {"role": "system", "content": (
                "你是采购助手。具体库存必须查工具；缺少编码先追问，不能猜编码。"
                "结果是模拟数据，回答须明确说明。found=false是未找到，不等于库存0。"
                "工具有error时说明失败，不编造结果。"
            )},
            {"role": "user", "content": question},
        ]
        async with AsyncOpenAI(
            api_key=api_key,
            base_url=os.getenv("LLM_BASE_URL", "https://api.deepseek.com"),
            timeout=60.0, max_retries=0,
        ) as llm:
            message = await ask_model(llm, messages, tools, "auto")
            if not message.tool_calls:
                print("模型直接回答：", message.content)
                return
            messages.append(message.model_dump(exclude_none=True))
            for tool_call in message.tool_calls:
                print("[3] 模型提出：", tool_call.function.name, tool_call.function.arguments)
                data = await execute_mcp_tool(session, tool_call, allowed)
                print("[5] MCP工具结果：", json.dumps(data, ensure_ascii=False))
                messages.append({
                    "role": "tool", "tool_call_id": tool_call.id,
                    "content": json.dumps(data, ensure_ascii=False),
                })
            final = await ask_model(llm, messages, tools, "none")
            print("[6] 最终回答：", final.content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?", default="请查询BP-001的库存。")
    parser.add_argument("--inspect", action="store_true", help="只检查MCP发现和调用，不访问模型")
    parser.add_argument("--url", help="连接已启动的HTTP MCP服务，例如http://127.0.0.1:9005/mcp")
    args = parser.parse_args()
    asyncio.run(asyncio.wait_for(run(args.question, args.inspect, args.url), timeout=120))

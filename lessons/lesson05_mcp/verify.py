"""无模型调用的MCP集成检查；验证真实子进程/HTTP协议链路。"""

import argparse
import asyncio

from lessons.lesson05_mcp.client import connect, result_data


async def verify(url=None):
    async with connect(url) as session:
        tools = (await session.list_tools()).tools
        assert len(tools) == 1 and tools[0].name == "query_inventory"
        schema = tools[0].inputSchema
        assert "part_code" in schema["required"]

        for code, stock in [("BP-001", 30), ("BP-002", 0)]:
            raw = await session.call_tool("query_inventory", {"part_code": code})
            data = result_data(raw)
            assert not raw.isError and data["found"] and data["available_stock"] == stock

        raw = await session.call_tool("query_inventory", {"part_code": "BP-999"})
        data = result_data(raw)
        assert not raw.isError and data["found"] is False and "available_stock" not in data

        for args in [{}, {"part_code": 123}, {"part_code": "   "}]:
            raw = await session.call_tool("query_inventory", args)
            assert raw.isError, args
        raw = await session.call_tool("not_registered", {})
        assert raw.isError

    print("MCP集成检查通过：工具发现、参数Schema、正常库存、零库存、未找到、3种非法参数、未知工具。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url")
    args = parser.parse_args()
    asyncio.run(asyncio.wait_for(verify(args.url), timeout=60))

"""MCP Server：独立进程，提供模拟库存；不调用大模型。"""

import argparse
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field


# 使用官方 MCP Python SDK 自带的 FastMCP，不是独立 fastmcp 包。
mcp = FastMCP("lesson05-inventory", host="127.0.0.1", port=9005)
INVENTORY = {"BP-001": 30, "BP-002": 0}


@mcp.tool()
def query_inventory(
    part_code: Annotated[str, Field(strict=True, min_length=1, max_length=64)],
) -> dict[str, Any]:
    """根据零件编码查询模拟库存，如 BP-001；用户未提供编码时先追问。"""
    code = part_code.strip().upper()
    if not code:
        raise ValueError("零件编码不能为空白。")
    if code not in INVENTORY:
        return {"source": "mock", "found": False, "part_code": code}
    return {
        "source": "mock", "found": True, "part_code": code,
        "available_stock": INVENTORY[code], "unit": "件",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--http", action="store_true", help="在127.0.0.1:9005/mcp提供HTTP服务")
    args = parser.parse_args()
    # 默认由客户端启动子进程，通过标准输入/输出传协议消息。
    # stdio 模式不要用 print 写日志到 stdout；否则会污染协议。
    mcp.run(transport="streamable-http" if args.http else "stdio")

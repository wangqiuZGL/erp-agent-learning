"""第六课工具服务：库存、缺口计算、供应商查询；全部为模拟数据和只读操作。"""

from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field


mcp = FastMCP("lesson06-procurement")
Code = Annotated[str, Field(strict=True, min_length=1, max_length=64)]
Count = Annotated[int, Field(strict=True, ge=0, le=1_000_000)]
PositiveCount = Annotated[int, Field(strict=True, ge=1, le=1_000_000)]
Days = Annotated[int, Field(strict=True, ge=1, le=365)]
INVENTORY = {"BP-001": 30, "BP-002": 0}
SUPPLIERS = {
    "BP-001": [
        {"name": "供应商A", "unit_price": 50, "lead_days": 3, "available_quantity": 100},
        {"name": "供应商B", "unit_price": 46, "lead_days": 10, "available_quantity": 500},
        {"name": "供应商C", "unit_price": 48, "lead_days": 5, "available_quantity": 50},
    ],
    "BP-002": [],
}


@mcp.tool()
def query_inventory(part_code: Code) -> dict[str, Any]:
    """按零件编码查询模拟可用库存；编码必须来自用户，不能猜测。"""
    code = part_code.strip().upper()
    if not code:
        raise ValueError("编码不能为空白。")
    if code not in INVENTORY:
        return {"source": "mock", "found": False, "part_code": code}
    return {
        "source": "mock", "found": True, "part_code": code,
        "available_stock": INVENTORY[code], "unit": "件",
    }


@mcp.tool()
def calculate_shortage(demand: PositiveCount, available_stock: Count) -> dict[str, Any]:
    """计算采购缺口；demand来自用户，available_stock必须来自此前库存查询结果。"""
    return {
        "demand": demand, "available_stock": available_stock,
        "purchase_quantity": max(demand - available_stock, 0),
    }


@mcp.tool()
def query_suppliers(part_code: Code, quantity: PositiveCount, max_lead_days: Days) -> dict[str, Any]:
    """按采购缺口数量和用户交期查询模拟供应商；quantity须来自此前缺口计算，不能猜测。"""
    code = part_code.strip().upper()
    if not code:
        raise ValueError("编码不能为空白。")
    if code not in SUPPLIERS:
        return {"source": "mock", "found": False, "part_code": code}
    rows = []
    for supplier in SUPPLIERS[code]:
        reasons = []
        if supplier["available_quantity"] < quantity:
            reasons.append("可供数量不足")
        if supplier["lead_days"] > max_lead_days:
            reasons.append("交期超出要求")
        rows.append({**supplier, "eligible": not reasons, "reasons": reasons})
    return {
        "source": "mock", "found": True, "part_code": code,
        "quantity": quantity, "max_lead_days": max_lead_days,
        "currency": "CNY", "suppliers": rows,
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")

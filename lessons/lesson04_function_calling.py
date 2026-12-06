"""第四课：模型提出调用 → Python 查询模拟库存 → 结果交回模型。"""

import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI


# 教学数据，不连接真实 ERP。未知型号不等于库存为 0。
INVENTORY = {"BP-001": 30, "BP-002": 0}


def query_inventory(part_code: str) -> dict:
    """工具的真实实现：由 Python 执行，而不是由模型执行。"""
    code = part_code.strip().upper()
    if code not in INVENTORY:
        return {"source": "mock", "found": False, "part_code": code}
    return {
        "source": "mock",
        "found": True,
        "part_code": code,
        "available_stock": INVENTORY[code],
        "unit": "件",
    }


# 工具说明给模型看；函数实现留在应用程序中。
TOOLS = [{
    "type": "function",
    "function": {
        "name": "query_inventory",
        "description": "根据零件编码查询教学用模拟库存。用户需提供编码，如 BP-001；缺少编码时先追问。",
        "parameters": {
            "type": "object",
            "properties": {
                "part_code": {
                    "type": "string",
                    "description": "零件编码，例如 BP-001",
                },
            },
            "required": ["part_code"],
            "additionalProperties": False,
        },
    },
}]

# 只允许执行这里注册的函数，不能 eval 模型返回的内容。
TOOL_FUNCTIONS = {"query_inventory": query_inventory}


def execute_tool(name: str, arguments: str) -> dict:
    if name not in TOOL_FUNCTIONS:
        return {"error": "unknown_tool", "message": "未注册的工具。"}
    try:
        args = json.loads(arguments)  # arguments 是 JSON 字符串，不是字典。
    except (json.JSONDecodeError, TypeError):
        return {"error": "invalid_arguments", "message": "参数必须是合法 JSON。"}
    # Schema 用于描述参数；本地仍要校验后才能执行。
    if (
        not isinstance(args, dict)
        or set(args) != {"part_code"}
        or not isinstance(args["part_code"], str)
        or not 1 <= len(args["part_code"].strip()) <= 64
    ):
        return {"error": "invalid_arguments", "message": "只接受非空字符串 part_code，最多64字符。"}
    return TOOL_FUNCTIONS[name](**args)  # **args 将字典展开为关键字参数。


def call_model(client: OpenAI, messages: list, tool_choice: str):
    response = client.chat.completions.create(
        model=os.getenv("LLM_MODEL", "deepseek-flash"),
        messages=messages,
        tools=TOOLS,
        tool_choice=tool_choice,
        stream=False,
        max_tokens=512,
        extra_body={"thinking": {"type": "disabled"}},
    )
    if response.choices[0].finish_reason == "length":
        raise RuntimeError("模型输出被截断，未继续执行，请缩短问题或调整 Token 上限。")
    return response.choices[0].message


def run(client: OpenAI, question: str) -> None:
    messages = [
        {"role": "system", "content": (
            "你是一名采购助手，用简洁中文回答。库存问题必须查工具；缺少编码先追问，不要猜编码。"
            "这是模拟库存演示，回答须明确为模拟数据。found=false 表示未找到，不能当作库存为0。"
            "如果工具返回error，如实说明错误，不编造库存。"
        )},
        {"role": "user", "content": question},
    ]
    print("用户：", question)

    # 第一次模型调用：允许模型决定是否需要工具。
    message = call_model(client, messages, tool_choice="auto")
    if not message.tool_calls:
        print("模型直接回答：", message.content)
        return

    # 保留包含 tool_calls 的 assistant 消息，建立完整的调用上下文。
    messages.append(message.model_dump(exclude_none=True))
    for tool_call in message.tool_calls:
        name = tool_call.function.name
        arguments = tool_call.function.arguments
        print(f"模型提出调用：{name}，参数：{arguments}")
        result = execute_tool(name, arguments)
        print("Python 执行结果：", json.dumps(result, ensure_ascii=False))
        messages.append({
            "role": "tool",
            "tool_call_id": tool_call.id,  # 关联这个调用，而不只是关联函数名。
            "content": json.dumps(result, ensure_ascii=False),
        })

    # 第二次模型调用：本课只总结已有结果，不再发起新工具调用。
    final = call_model(client, messages, tool_choice="none")
    print("最终回答：", final.content)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?", default="请查一下 BP-001 的可用库存。")
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        raise SystemExit("请在项目根目录 .env 中设置 DEEPSEEK_API_KEY。")
    with OpenAI(
        api_key=api_key,
        base_url=os.getenv("LLM_BASE_URL", "https://api.deepseek.com"),
        timeout=60.0,
        max_retries=0,
    ) as client:
        run(client, args.question)


if __name__ == "__main__":
    main()

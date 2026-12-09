"""执行循环：模型决定下一步，程序负责消息、计数和停止策略。"""

import json
from dataclasses import dataclass


@dataclass
class LoopResult:
    status: str
    answer: str
    model_calls: int
    tool_calls: int
    messages: list


def fingerprint(tool_call) -> str:
    """把JSON键排序，识别参数相同但字符串格式不同的重复调用。"""
    try:
        args = json.loads(tool_call.function.arguments)
        normalized = json.dumps(args, sort_keys=True, ensure_ascii=False)
    except (json.JSONDecodeError, TypeError):
        normalized = repr(tool_call.function.arguments)
    return tool_call.function.name + ":" + normalized


async def agent_loop(messages, tools, ask_model, execute_tool, *, max_model_calls=6, max_tool_calls=8):
    if max_model_calls < 1 or max_tool_calls < 0:
        raise ValueError("模型请求上限至少1，工具调用上限不能小于0。")
    tool_count = 0
    seen = set()

    for round_number in range(1, max_model_calls + 1):
        print(f"\n[第{round_number}轮] 请求模型，已调用工具{tool_count}次")
        message = await ask_model(messages, tools)
        messages.append(message.model_dump(exclude_none=True))

        if not message.tool_calls:
            # 代表模型给出最终消息或追问，不代表业务任务已独立验收。
            return LoopResult("final_answer", message.content or "", round_number, tool_count, messages)

        calls = message.tool_calls
        keys = [fingerprint(call) for call in calls]
        stop = None
        if round_number == max_model_calls:
            stop = "model_limit"  # 没有下一次模型请求预算，不再开始新工具操作。
        elif tool_count + len(calls) > max_tool_calls:
            stop = "tool_limit"  # 整批预检，避免只执行一部分。
        elif len(set(keys)) != len(keys) or any(key in seen for key in keys):
            stop = "repeated_call"

        if stop:
            # 给每个未执行的调用补一条结果，保持消息历史成对完整。
            for call in calls:
                messages.append({
                    "role": "tool", "tool_call_id": call.id,
                    "content": json.dumps({"error": stop, "executed": False}),
                })
            return LoopResult(
                stop, "已停止：" + stop + "。任务可能尚未完成，请检查已有结果。",
                round_number, tool_count, messages,
            )

        # 一条模型响应可以提出多个调用；这里逐个执行并分别回填结果。
        for call, key in zip(calls, keys):
            seen.add(key)
            tool_count += 1  # 校验失败和执行失败也消耗一次工具尝试预算。
            print("模型选择工具：", call.function.name, call.function.arguments)
            try:
                data = await execute_tool(call)
            except Exception as exc:
                # 不把内部异常细节回传给模型；保留类别用于排查。
                print("工具异常：", type(exc).__name__)
                data = {"error": "tool_execution_failed", "message": "本次工具执行失败，未取得结果。"}
            print("工具结果：", json.dumps(data, ensure_ascii=False))
            messages.append({
                "role": "tool", "tool_call_id": call.id,
                "content": json.dumps(data, ensure_ascii=False),
            })
        # 本轮结束，带上新增消息再次请求模型；不强制立即总结。

"""第三课：FastAPI 接收请求，将模型流转换为浏览器可读的 SSE。"""

import json
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from openai import AsyncOpenAI, OpenAIError
from pydantic import BaseModel, Field


load_dotenv(Path(__file__).resolve().parents[2] / ".env")
app = FastAPI(title="ERP Agent · 第三课")
logger = logging.getLogger(__name__)


class ChatRequest(BaseModel):
    # FastAPI 根据类型读取 JSON；Pydantic 检查消息长度。
    message: str = Field(min_length=1, max_length=2000)


def sse(event: str, data: dict) -> str:
    # SSE：事件类型 + 数据 + 空行。json.dumps 会转义回答中的换行。
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.get("/")
async def index():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.post("/api/chat/stream")
async def chat(body: ChatRequest, request: Request):
    message = body.message.strip()
    if not message:
        raise HTTPException(status_code=422, detail="消息不能为空。")
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        raise HTTPException(status_code=503, detail="请在项目 .env 中配置模型密钥。")

    async def generate():
        try:
            # 异步客户端在等待网络时让出执行权；退出时关闭连接。
            async with AsyncOpenAI(
                api_key=api_key,
                base_url=os.getenv("LLM_BASE_URL", "https://api.deepseek.com"),
                timeout=60.0,
                max_retries=0,
            ) as client:
                stream = await client.chat.completions.create(
                    model=os.getenv("LLM_MODEL", "deepseek-flash"),
                    messages=[
                        {"role": "system", "content": "你是一名采购助手，用简洁中文回答。尚未接入ERP工具，不要声称已查询或操作真实数据。"},
                        {"role": "user", "content": message},
                    ],
                    stream=True,
                    max_tokens=400,
                    extra_body={"thinking": {"type": "disabled"}},
                )
                async with stream:
                    async for chunk in stream:
                        if await request.is_disconnected():
                            return
                        if not chunk.choices:
                            continue
                        text = chunk.choices[0].delta.content
                        if text:
                            yield sse("token", {"content": text})
                        if chunk.choices[0].finish_reason == "length":
                            yield sse("error", {"message": "回答达到Token上限，已显示部分内容。"})
                            return
            yield sse("done", {})
        except OpenAIError as exc:
            # 不把上游错误原文发给页面，避免暴露请求配置。
            logger.warning("Model call failed: %s", type(exc).__name__)
            yield sse("error", {"message": "模型调用失败，请检查密钥、网络或服务额度后重试。"})

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

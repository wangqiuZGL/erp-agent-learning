"""第二课：一次最小的大模型调用。"""

import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI


# 从项目根目录加载配置；不依赖运行命令时所在的目录。
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

api_key = os.getenv("DEEPSEEK_API_KEY")
if not api_key:
    raise SystemExit("请先在项目根目录 .env 中设置 DEEPSEEK_API_KEY。")

# OpenAI 是兼容接口的客户端名称；请求实际发送到 DeepSeek。
client = OpenAI(
    api_key=api_key,
    base_url=os.getenv("LLM_BASE_URL", "https://api.deepseek.com"),
    timeout=60.0,
    max_retries=0,
)

response = client.chat.completions.create(
    model=os.getenv("LLM_MODEL", "deepseek-flash"),
    messages=[
        {"role": "system", "content": "你是一名采购助手，用简洁的中文回答。"},
        {"role": "user", "content": "用两句话介绍你可以怎样协助采购工作。"},
    ],
    stream=False,
    max_tokens=200,
    extra_body={"thinking": {"type": "disabled"}},
)

print(response.choices[0].message.content)

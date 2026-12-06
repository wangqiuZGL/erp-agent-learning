# 第二课：最小大模型调用

## 四步流程

读 `.env` 配置 → 创建客户端 → 发送消息 → 提取回答。

## 核心写法

| 写法 | 作用 |
| --- | --- |
| `load_dotenv(...)` | 加载配置，避免在代码中写入密钥 |
| `api_key` | 服务鉴权与用量关联 |
| `base_url` | API 服务地址；本例指向 DeepSeek |
| `model` | 选择模型，本例默认 `deepseek-flash` |
| `messages` | 本次发送给模型的消息列表 |
| `stream=False` | 等待生成完成，一次取得响应 |
| `max_tokens=200` | 限制生成 Token 数；Token 不等于字符，过小可能截断回答 |
| `extra_body` | 传入服务商扩展参数；本例关闭 DeepSeek 思考模式 |
| `response.choices[0].message.content` | 提取第一条候选回答的文本 |

## 消息角色

- `system`：应用设置的行为要求。
- `user`：用户输入。
- `assistant`：模型的回答；多轮对话时需带回所需历史。

## 易混点

- SDK 是请求封装工具包；使用 `OpenAI` 客户端不表示一定访问 OpenAI，实际目标由 `base_url` 决定。
- 提示词写“采购助手”不会赋予 ERP 操作能力，工具需另行实现。
- `os.getenv("LLM_MODEL", "deepseek-flash")`：优先读取环境变量，未设置时用默认值。
- `timeout=60.0` 设置请求超时，`max_retries=0` 关闭自动重试。
- 当前只是单次调用，尚无 Agent Loop、工具或持久化记忆。

## 验证与面试要点

课堂原示例已使用实际 DeepSeek 配置调用成功。回答文案可能随调用变化。

能解释：客户端配置、消息结构、非流式请求，以及如何从结构化响应中提取文本。

参考：[DeepSeek 官方首次调用示例](https://api-docs.deepseek.com/)

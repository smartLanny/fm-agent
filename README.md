# fm-agent

**Apple Foundation Models 的 Python 反代理 — 同时提供 OpenAI 和 Anthropic 兼容 API。**

macOS 26+ 内置 `fm` CLI，可调用 Apple 设备端 Foundation Models。本项目将其封装为标准 API，让任何支持 OpenAI 或 Claude SDK 的应用直接接入，包括 agent 框架（OpenHands、Hermes、LangChain 等）。

## 快速开始

```bash
git clone https://github.com/smartLanny/fm-agent.git
cd fm-agent
python3 -m fm_agent serve --port 11434
```

无需安装任何依赖，纯 Python 标准库实现。

## API

| 端点 | 格式 | 地址 |
|------|------|------|
| OpenAI 对话 | `POST` | `http://127.0.0.1:11434/v1/chat/completions` |
| Anthropic 对话 | `POST` | `http://127.0.0.1:11434/v1/messages` |
| 模型列表 | `GET` | `http://127.0.0.1:11434/v1/models` |
| 健康检查 | `GET` | `http://127.0.0.1:11434/health` |

**认证**: `Authorization: Bearer siri` 或 `x-api-key: siri`

## 使用示例

### OpenAI SDK

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:11434/v1", api_key="siri")
response = client.chat.completions.create(
    model="fm-system",
    messages=[{"role": "user", "content": "hello"}],
)
print(response.choices[0].message.content)
```

### Anthropic SDK

```python
import anthropic

client = anthropic.Anthropic(base_url="http://127.0.0.1:11434", api_key="siri")
message = client.messages.create(
    model="fm-system",
    max_tokens=1024,
    messages=[{"role": "user", "content": "hello"}],
)
print(message.content[0].text)
```

### Agent 框架接入

```python
# LangChain
from langchain_openai import ChatOpenAI
llm = ChatOpenAI(base_url="http://127.0.0.1:11434/v1", api_key="siri", model="fm-system")

# OpenHands / Hermes 等框架同样配置即可
```

## 模型

| 模型 | 说明 | API 可用 |
|------|------|----------|
| `fm-system` | 设备端模型，离线运行 | ✅ |
| `fm-pcc` | Private Cloud Compute | ❌ (仅交互式) |

## 要求

- macOS 26+ / Apple Silicon
- Python 3.10+
- `fm` CLI（macOS 26 自带）

## License

MIT

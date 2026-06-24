# fm-agent

**Apple Foundation Models 的 Python 反代理 — 支持 OpenAI + Anthropic 双格式 API，内置 Agent 工具调用。**

macOS 26+ 内置 `fm` CLI，可调用 Apple Foundation Models（设备端 `system` + 云端 `pcc`）。本项目将其封装为标准 API 服务，可直接替换 OpenAI/Claude SDK 的后端。

## 特性

- 🔄 **双格式 API** — 同时支持 OpenAI `/v1/chat/completions` 和 Anthropic `/v1/messages`
- 🛠️ **内置 Agent** — 8 个工具（shell、文件读写、grep、Python 执行等）
- 🔑 **统一认证** — 单个 API Key 访问所有端点
- 🐍 **纯 Python** — 无第三方依赖，标准库实现
- ⚡ **多线程** — 支持并发请求

## 快速开始

```bash
# 克隆
git clone https://github.com/yourname/fm-agent.git
cd fm-agent

# 启动（无需安装依赖）
python3 -m fm_agent serve --port 11434
```

## API 地址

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
    messages=[{"role": "user", "content": "翻译: 今天天气真好"}],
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
    messages=[{"role": "user", "content": "翻译: 今天天气真好"}],
)
print(message.content[0].text)
```

### curl

```bash
curl http://127.0.0.1:11434/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer siri" \
  -d '{"model":"fm-system","messages":[{"role":"user","content":"hello"}]}'
```

## Agent 工具调用

在请求中传入 `tools` 参数启用 Agent 模式：

```python
message = client.messages.create(
    model="fm-system",
    max_tokens=200,
    tools=[{
        "type": "tool_definition",
        "name": "shell",
        "description": "Execute a shell command",
        "input_schema": {"type": "object", "properties": {"command": {"type": "string"}}}
    }],
    messages=[{"role": "user", "content": "whoami"}],
)
```

### 内置工具

| 工具 | 说明 |
|------|------|
| `shell` | 执行 shell 命令 |
| `read_file` | 读取文件 |
| `write_file` | 写入文件 |
| `edit_file` | 查找替换 |
| `list_files` | 列出目录 |
| `search` | grep 搜索 |
| `python` | 执行 Python |
| `web_fetch` | 获取网页 |

## CLI 用法

```bash
# 启动 API 服务
python3 -m fm_agent serve --port 11434

# 交互式聊天
python3 -m fm_agent chat

# 单次提问（自动调用工具）
python3 -m fm_agent ask "列出当前目录的文件"

# 查看工具
python3 -m fm_agent tools
```

## 模型

| 模型 | 说明 | API 可用 |
|------|------|----------|
| `fm-system` | 设备端模型，离线运行 | ✅ |
| `fm-pcc` | Private Cloud Compute | ❌ (仅交互式) |

## 与 fm-proxy 的区别

| 特性 | fm-agent | fm-proxy |
|------|----------|----------|
| 语言 | Python | Node.js |
| Anthropic API | ✅ | ❌ |
| Agent 工具调用 | ✅ (8 个内置工具) | ❌ |
| 第三方依赖 | 无 | 无 |
| 流式输出 | ✅ | ✅ |

## 要求

- macOS 26+
- Apple Silicon Mac
- Python 3.10+

## License

MIT

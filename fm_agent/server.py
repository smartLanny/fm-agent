"""OpenAI-compatible HTTP server for FM Agent."""

import json
import sys
import time
import uuid
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

from .client import FMClient
from .agent import FMAgent
from .tools import get_tool_definitions, execute_tool


class FMHandler(BaseHTTPRequestHandler):
    """HTTP handler for OpenAI-compatible API."""

    agent: FMAgent = None  # Set by server setup

    def log_message(self, format, *args):
        sys.stderr.write(f"[fm-agent] {args[0]}\n")

    def _send_json(self, data: dict, status: int = 200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(body))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _check_auth(self):
        """Check API key (siri)."""
        auth = self.headers.get("Authorization", "")
        key = self.headers.get("x-api-key", "")
        if auth == "Bearer siri" or key == "siri" or auth == "Bearer fm" or key == "fm":
            return True
        return False

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path

        if path == "/health":
            self._send_json({"status": "ok", "model": "fm-system"})

        elif path == "/v1/models":
            self._send_json({
                "object": "list",
                "data": [
                    {"id": "fm-system", "object": "model", "owned_by": "apple"},
                    {"id": "fm-pcc", "object": "model", "owned_by": "apple"},
                ],
            })

        elif path == "/v1/tools":
            self._send_json({"tools": get_tool_definitions()})

        else:
            self._send_json({"error": "Not found"}, 404)

    def do_POST(self):
        path = urlparse(self.path).path

        # Auth check for API endpoints
        if path in ("/v1/chat/completions", "/v1/messages"):
            if not self._check_auth():
                self._send_json({"error": "Invalid API key"}, 401)
                return

        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length)) if length else {}

        if path == "/v1/chat/completions":
            self._handle_chat_completions(body)
        elif path == "/v1/messages":
            self._handle_anthropic_messages(body)
        else:
            self._send_json({"error": "Not found"}, 404)

    def _handle_chat_completions(self, body: dict):
        messages = body.get("messages", [])
        model = body.get("model", "fm-system")
        tools = body.get("tools")
        temperature = body.get("temperature", 0.7)
        max_tokens = body.get("max_tokens", 4096)
        stream = body.get("stream", False)
        use_agent = body.get("agent", False)  # Agent off by default
        use_tools = bool(tools) or use_agent  # Only inject tools if requested

        if not messages:
            self._send_json({"error": "messages is required"}, 400)
            return

        # Pick model
        if "pcc" in model:
            self.agent.client.model = "pcc"
        else:
            self.agent.client.model = "system"

        # Get last user message
        last_user_msg = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                last_user_msg = msg.get("content", "")
                break

        if not last_user_msg:
            self._send_json({"error": "No user message found"}, 400)
            return

        if stream:
            self._handle_stream(messages, last_user_msg, temperature, max_tokens, model, use_agent)
            return

        # Run agent loop
        result = self.agent.run(
            user_message=last_user_msg,
            messages=messages[:-1],
            temperature=temperature,
            max_tokens=max_tokens,
            use_tools=use_tools,
        )

        response = {
            "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": result["content"],
                },
                "finish_reason": "stop",
            }],
            "usage": {
                "prompt_tokens": sum(len(m.get("content", "").split()) for m in messages),
                "completion_tokens": len(result["content"].split()),
                "total_tokens": 0,
            },
        }
        response["usage"]["total_tokens"] = (
            response["usage"]["prompt_tokens"] + response["usage"]["completion_tokens"]
        )

        self._send_json(response)

    def _handle_stream(self, messages, last_user_msg, temperature, max_tokens, model, use_agent):
        """Stream SSE response."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

        result = self.agent.run(
            user_message=last_user_msg,
            messages=messages[:-1],
            temperature=temperature,
            max_tokens=max_tokens,
        )

        chunk_id = f"chatcmpl-{uuid.uuid4().hex[:12]}"
        content = result["content"]

        # Send content in chunks
        for i in range(0, len(content), 20):
            chunk = content[i:i+20]
            data = json.dumps({
                "id": chunk_id,
                "object": "chat.completion.chunk",
                "created": int(time.time()),
                "model": model,
                "choices": [{
                    "index": 0,
                    "delta": {"content": chunk},
                    "finish_reason": None,
                }],
            })
            self.wfile.write(f"data: {data}\n\n".encode())
            self.wfile.flush()

        # Send final chunk
        final = json.dumps({
            "id": chunk_id,
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": model,
            "choices": [{
                "index": 0,
                "delta": {},
                "finish_reason": "stop",
            }],
        })
        self.wfile.write(f"data: {final}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()


    def _handle_anthropic_messages(self, body: dict):
        """Handle Anthropic /v1/messages format."""
        model = body.get("model", "fm-system")
        messages = body.get("messages", [])
        system = body.get("system", "")
        max_tokens = body.get("max_tokens", 4096)
        tools = body.get("tools", [])

        if not messages:
            self._send_json({"error": "messages is required"}, 400)
            return

        # Pick FM model
        self.agent.client.model = "pcc" if "pcc" in model else "system"

        # Convert Anthropic tools to our format
        our_tools = []
        for t in tools:
            if t.get("type") == "tool_definition":
                our_tools.append({
                    "type": "function",
                    "function": {
                        "name": t["name"],
                        "description": t.get("description", ""),
                        "parameters": t.get("input_schema", {}),
                    }
                })

        # Get last user message
        last_user_msg = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                content = msg.get("content", "")
                if isinstance(content, list):
                    content = " ".join(
                        b.get("text", "") for b in content if b.get("type") == "text"
                    )
                last_user_msg = content
                break

        if not last_user_msg:
            self._send_json({"error": "No user message found"}, 400)
            return

        # Build context messages
        context = []
        if system:
            context.append({"role": "system", "content": system})
        for msg in messages[:-1]:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if isinstance(content, list):
                content = " ".join(
                    b.get("text", "") for b in content if b.get("type") == "text"
                )
            context.append({"role": role, "content": content})

        result = self.agent.run(
            user_message=last_user_msg,
            messages=context,
            max_tokens=max_tokens,
            use_tools=bool(tools),
        )

        # Build Anthropic-format response
        response = {
            "id": f"msg_{uuid.uuid4().hex[:24]}",
            "type": "message",
            "role": "assistant",
            "content": [{"type": "text", "text": result["content"]}],
            "model": model,
            "stop_reason": "end_turn",
            "usage": {
                "input_tokens": sum(len(m.get("content", "").split()) for m in messages),
                "output_tokens": len(result["content"].split()),
            },
        }

        self._send_json(response)


def serve(host: str = "127.0.0.1", port: int = 11434, model: str = "system"):
    """Start the OpenAI-compatible server."""
    agent = FMAgent(model=model)
    FMHandler.agent = agent

    server = HTTPServer((host, port), FMHandler)
    print(f"🚀 FM Agent server running on http://{host}:{port}")
    print(f"   Model: {model}")
    print(f"   Endpoints:")
    print(f"     GET  /health")
    print(f"     GET  /v1/models")
    print(f"     POST /v1/chat/completions")
    print(f"     GET  /v1/tools")
    print(f"     POST /v1/messages           (Anthropic format)")
    print(f"\n   Usage with OpenAI SDK:")
    print(f"     client = OpenAI(base_url='http://{host}:{port}/v1', api_key='fm')")
    print(f"     client.chat.completions.create(model='fm-system', messages=[...])")
    print()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.shutdown()

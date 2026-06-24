"""OpenAI + Anthropic compatible HTTP server for Apple Foundation Models."""

import json
import sys
import time
import uuid
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from urllib.parse import urlparse

from .client import FMClient


class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True


client = FMClient(model="system")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write(f"[fm] {args[0]}\n")

    def _json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(body))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _check_auth(self):
        auth = self.headers.get("Authorization", "")
        key = self.headers.get("x-api-key", "")
        return auth == "Bearer siri" or key == "siri"

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, x-api-key")
        self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/health":
            self._json({"status": "ok", "model": "fm-system"})
        elif path == "/v1/models":
            self._json({"object": "list", "data": [
                {"id": "fm-system", "object": "model", "owned_by": "apple"},
                {"id": "fm-pcc", "object": "model", "owned_by": "apple"},
            ]})
        else:
            self._json({"error": "Not found"}, 404)

    def do_POST(self):
        path = urlparse(self.path).path
        if path in ("/v1/chat/completions", "/v1/messages"):
            if not self._check_auth():
                self._json({"error": "Invalid API key"}, 401)
                return

        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length)) if length else {}

        if path == "/v1/chat/completions":
            self._handle_openai(body)
        elif path == "/v1/messages":
            self._handle_anthropic(body)
        else:
            self._json({"error": "Not found"}, 404)

    def _get_last_user_msg(self, messages):
        for msg in reversed(messages):
            if msg.get("role") == "user":
                c = msg.get("content", "")
                if isinstance(c, list):
                    c = " ".join(b.get("text", "") for b in c if b.get("type") == "text")
                return c
        return ""

    def _build_prompt(self, messages, system=""):
        parts = []
        if system:
            parts.append(f"Instructions: {system}")
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if isinstance(content, list):
                content = " ".join(b.get("text", "") for b in content if b.get("type") == "text")
            if role == "system":
                parts.append(f"Instructions: {content}")
            elif role == "user":
                parts.append(f"User: {content}")
            elif role == "assistant":
                parts.append(f"Assistant: {content}")
        return "\n".join(parts)

    def _handle_openai(self, body):
        messages = body.get("messages", [])
        model = body.get("model", "fm-system")
        if not messages:
            self._json({"error": "messages is required"}, 400)
            return

        client.model = "pcc" if "pcc" in model else "system"
        prompt = self._build_prompt(messages)

        try:
            content = client.respond(prompt=prompt)
        except Exception as e:
            self._json({"error": str(e)}, 500)
            return

        self._json({
            "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": len(prompt.split()), "completion_tokens": len(content.split()),
                      "total_tokens": len(prompt.split()) + len(content.split())},
        })

    def _handle_anthropic(self, body):
        messages = body.get("messages", [])
        model = body.get("model", "fm-system")
        system = body.get("system", "")
        max_tokens = body.get("max_tokens", 4096)
        if not messages:
            self._json({"error": "messages is required"}, 400)
            return

        client.model = "pcc" if "pcc" in model else "system"
        prompt = self._build_prompt(messages, system)

        try:
            content = client.respond(prompt=prompt)
        except Exception as e:
            self._json({"error": str(e)}, 500)
            return

        self._json({
            "id": f"msg_{uuid.uuid4().hex[:24]}",
            "type": "message",
            "role": "assistant",
            "content": [{"type": "text", "text": content}],
            "model": model,
            "stop_reason": "end_turn",
            "usage": {"input_tokens": len(prompt.split()), "output_tokens": len(content.split())},
        })


def serve(host="127.0.0.1", port=11434, model="system"):
    client.model = model
    print(f"🚀 fm-agent: http://{host}:{port}")
    print(f"   OpenAI:     POST /v1/chat/completions (Bearer siri)")
    print(f"   Anthropic:  POST /v1/messages (x-api-key: siri)")
    print()
    ThreadingHTTPServer((host, port), Handler).serve_forever()

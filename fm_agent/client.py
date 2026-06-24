"""FM CLI client - wraps fm respond / fm serve."""

import json
import subprocess
import sys
from typing import Optional

class FMClient:
    """Call Apple Foundation Models via CLI."""

    def __init__(self, model: str = "system", base_url: Optional[str] = None):
        self.model = model
        self.base_url = base_url  # If set, use fm serve HTTP API instead of CLI

    def respond(self, prompt: str, instructions: Optional[str] = None,
                temperature: float = 0.7, max_tokens: int = 4096,
                stream: bool = False) -> str:
        """Single-turn generation via fm respond."""
        cmd = ["fm", "respond", "--model", self.model, "--no-stream"]
        if instructions:
            cmd += ["--instructions", instructions]
        cmd.append(prompt)

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            raise RuntimeError(f"fm respond failed: {result.stderr.strip()}")
        return result.stdout.strip()

    def chat_completion(self, messages: list, model: str = "fm-system",
                        tools: Optional[list] = None,
                        temperature: float = 0.7,
                        max_tokens: int = 4096,
                        stream: bool = False) -> dict:
        """OpenAI-compatible chat completion. Converts messages to fm prompt."""
        # Build prompt from message history
        system_msg = ""
        prompt_parts = []

        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "system":
                system_msg = content
            elif role == "user":
                prompt_parts.append(f"User: {content}")
            elif role == "assistant":
                prompt_parts.append(f"Assistant: {content}")
            elif role == "tool":
                prompt_parts.append(f"Tool Result [{msg.get('tool_call_id', '')}]: {content}")

        prompt = "\n".join(prompt_parts)

        # If tools are defined, add tool calling instructions
        tool_defs = ""
        if tools:
            tool_defs = "\n\nYou have access to the following tools:\n"
            for t in tools:
                func = t.get("function", {})
                tool_defs += f"- {func.get('name', 'unknown')}: {func.get('description', '')}\n"
                params = func.get("parameters", {}).get("properties", {})
                if params:
                    tool_defs += f"  Parameters: {json.dumps(params, indent=2)}\n"
            tool_defs += (
                '\nTo use a tool, respond with: <tool_call>{"name":"tool_name","arguments":{...}}</tool_call>\n'
                "Only call one tool at a time. After receiving tool results, continue reasoning."
            )

        full_prompt = prompt + tool_defs
        response_text = self.respond(
            prompt=full_prompt,
            instructions=system_msg or "You are a helpful assistant.",
            temperature=temperature,
            max_tokens=max_tokens,
        )

        # Build OpenAI-compatible response
        message = {"role": "assistant", "content": response_text, "tool_calls": []}

        # Parse tool calls from response
        import re
        tool_call_pattern = r'<tool_call>(.*?)</tool_call>'
        matches = re.findall(tool_call_pattern, response_text, re.DOTALL)

        tool_calls = []
        for i, match in enumerate(matches):
            try:
                tc = json.loads(match)
                tool_calls.append({
                    "id": f"call_{i}_{hash(match) % 100000:05d}",
                    "type": "function",
                    "function": {
                        "name": tc.get("name", ""),
                        "arguments": json.dumps(tc.get("arguments", {})),
                    }
                })
            except json.JSONDecodeError:
                continue

        if tool_calls:
            message["tool_calls"] = tool_calls
            # Remove <tool_call> tags from content
            clean_content = re.sub(r'<tool_call>.*?</tool_call>', '', response_text, flags=re.DOTALL).strip()
            message["content"] = clean_content

        return {
            "id": f"chatcmpl-{hash(prompt) % 1000000:06d}",
            "object": "chat.completion",
            "model": model,
            "choices": [{
                "index": 0,
                "message": message,
                "finish_reason": "stop" if not tool_calls else "tool_calls",
            }],
            "usage": {
                "prompt_tokens": len(prompt.split()),
                "completion_tokens": len(response_text.split()),
                "total_tokens": len(prompt.split()) + len(response_text.split()),
            }
        }

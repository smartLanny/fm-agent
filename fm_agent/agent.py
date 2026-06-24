"""Agent with tool-calling loop."""

import json
import re
from typing import Optional
from .client import FMClient
from .tools import get_tool_definitions, execute_tool


class FMAgent:
    """Agent that runs FM model with tool-calling loop."""

    def __init__(self, model: str = "system", max_iterations: int = 10,
                 system_prompt: Optional[str] = None):
        self.client = FMClient(model=model)
        self.max_iterations = max_iterations
        self.system_prompt = system_prompt or (
            "You are a helpful AI assistant running on Apple's on-device Foundation Model. "
            "You have access to tools for shell commands, file operations, and more. "
            "Use tools when needed to complete tasks. Think step by step."
        )
        self.tools = get_tool_definitions()

    def run(self, user_message: str, messages: Optional[list] = None,
            temperature: float = 0.7, max_tokens: int = 4096,
            use_tools: bool = False,
            on_tool_call=None, on_token=None) -> dict:
        """Run agent loop. Returns final response dict.
        use_tools: if False, skip tool definitions (for pure chat/translation).
        """
        if messages is None:
            messages = [{"role": "system", "content": self.system_prompt}]

        messages.append({"role": "user", "content": user_message})

        for iteration in range(self.max_iterations):
            # Build prompt from full message history
            response_text = self._call_model(messages, temperature, max_tokens, use_tools)

            # Append assistant response
            messages.append({"role": "assistant", "content": response_text})

            # Check for tool calls
            tool_calls = self._parse_tool_calls(response_text)
            if not tool_calls:
                # No tools called — return final response
                return {
                    "content": response_text,
                    "messages": messages,
                    "iterations": iteration + 1,
                    "tool_calls_made": sum(
                        1 for m in messages if m.get("role") == "tool"
                    ),
                }

            # Execute each tool call
            for tc in tool_calls:
                tool_name = tc["name"]
                tool_args = tc["arguments"]
                tool_id = tc.get("id", f"call_{iteration}")

                if on_tool_call:
                    on_tool_call(tool_name, tool_args)

                result = execute_tool(tool_name, tool_args)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_id,
                    "content": result,
                })

        # Max iterations reached
        return {
            "content": messages[-1].get("content", "(max iterations reached)"),
            "messages": messages,
            "iterations": self.max_iterations,
            "tool_calls_made": sum(
                1 for m in messages if m.get("role") == "tool"
            ),
        }

    def _call_model(self, messages: list, temperature: float, max_tokens: int,
                    use_tools: bool = False) -> str:
        """Call FM model with messages."""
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
                tool_id = msg.get("tool_call_id", "")
                prompt_parts.append(f"Tool Result [{tool_id}]: {content}")

        prompt = "\n".join(prompt_parts)

        # Only add tool defs when tools are enabled
        if use_tools:
            prompt += "\n\nTools: shell(cmd), read_file(path), write_file(path,content), list_files(path), search(query), python(code). Call: <tool_call>{\"name\":\"tool_name\",\"arguments\":{...}}</tool_call>"

        return self.client.respond(
            prompt=prompt,
            instructions=system_msg,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    def _parse_tool_calls(self, text: str) -> list[dict]:
        """Parse <tool_call> tags from model output."""
        pattern = r'<tool_call>(.*?)</tool_call>'
        matches = re.findall(pattern, text, re.DOTALL)
        tool_calls = []
        for i, match in enumerate(matches):
            try:
                tc = json.loads(match.strip())
                tool_calls.append({
                    "id": f"call_{i}",
                    "name": tc.get("name", ""),
                    "arguments": tc.get("arguments", {}),
                })
            except json.JSONDecodeError:
                continue
        return tool_calls

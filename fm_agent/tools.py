"""Built-in tools for the FM Agent."""

import json
import os
import subprocess
import glob as globmod
from typing import Any, Callable

# Tool registry
TOOLS: dict[str, dict] = {}

def tool(name: str, description: str, parameters: dict):
    """Decorator to register a tool."""
    def decorator(func: Callable):
        TOOLS[name] = {
            "function": {
                "name": name,
                "description": description,
                "parameters": parameters,
            },
            "handler": func,
        }
        return func
    return decorator

def get_tool_definitions() -> list[dict]:
    """Return OpenAI-compatible tool definitions."""
    return [{"type": "function", "function": t["function"]} for t in TOOLS.values()]

def execute_tool(name: str, arguments: dict) -> str:
    """Execute a tool by name with arguments. Returns string result."""
    if name not in TOOLS:
        return json.dumps({"error": f"Unknown tool: {name}"})
    try:
        result = TOOLS[name]["handler"](**arguments)
        return result if isinstance(result, str) else json.dumps(result)
    except Exception as e:
        return json.dumps({"error": str(e)})


# ── Built-in tools ──────────────────────────────────────────────

@tool("shell", "Execute a shell command and return its output.", {
    "type": "object",
    "properties": {
        "command": {"type": "string", "description": "Shell command to execute"},
        "workdir": {"type": "string", "description": "Working directory (optional)"},
    },
    "required": ["command"],
})
def shell_tool(command: str, workdir: str = None) -> str:
    cwd = workdir or os.path.expanduser("~")
    result = subprocess.run(
        command, shell=True, capture_output=True, text=True,
        timeout=60, cwd=cwd,
    )
    output = result.stdout + result.stderr
    return output[:8000] if output else "(no output)"


@tool("read_file", "Read the contents of a file.", {
    "type": "object",
    "properties": {
        "path": {"type": "string", "description": "File path to read"},
        "limit": {"type": "integer", "description": "Max lines to read (optional)"},
    },
    "required": ["path"],
})
def read_file_tool(path: str, limit: int = 200) -> str:
    path = os.path.expanduser(path)
    if not os.path.exists(path):
        return json.dumps({"error": f"File not found: {path}"})
    with open(path, "r", errors="replace") as f:
        lines = [f.readline() for _ in range(limit)]
    return "".join(lines)


@tool("write_file", "Write content to a file.", {
    "type": "object",
    "properties": {
        "path": {"type": "string", "description": "File path to write"},
        "content": {"type": "string", "description": "Content to write"},
    },
    "required": ["path", "content"],
})
def write_file_tool(path: str, content: str) -> str:
    path = os.path.expanduser(path)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        f.write(content)
    return json.dumps({"status": "ok", "path": path, "bytes": len(content)})


@tool("list_files", "List files in a directory.", {
    "type": "object",
    "properties": {
        "path": {"type": "string", "description": "Directory path (default: current dir)"},
        "pattern": {"type": "string", "description": "Glob pattern filter (optional)"},
    },
})
def list_files_tool(path: str = ".", pattern: str = None) -> str:
    path = os.path.expanduser(path)
    if pattern:
        entries = globmod.glob(os.path.join(path, pattern))
    else:
        entries = sorted(os.listdir(path))
    # Show type and size
    result = []
    for e in entries[:100]:
        full = os.path.join(path, e)
        kind = "d" if os.path.isdir(full) else "f"
        size = os.path.getsize(full) if os.path.isfile(full) else 0
        result.append(f"[{kind}] {e} ({size}B)")
    return "\n".join(result) if result else "(empty)"


@tool("edit_file", "Replace a string in a file.", {
    "type": "object",
    "properties": {
        "path": {"type": "string", "description": "File path"},
        "old_text": {"type": "string", "description": "Text to find"},
        "new_text": {"type": "string", "description": "Replacement text"},
    },
    "required": ["path", "old_text", "new_text"],
})
def edit_file_tool(path: str, old_text: str, new_text: str) -> str:
    path = os.path.expanduser(path)
    with open(path, "r") as f:
        content = f.read()
    if old_text not in content:
        return json.dumps({"error": "old_text not found in file"})
    new_content = content.replace(old_text, new_text, 1)
    with open(path, "w") as f:
        f.write(new_content)
    return json.dumps({"status": "ok", "replaced": True})


@tool("search", "Search for text in files using grep.", {
    "type": "object",
    "properties": {
        "query": {"type": "string", "description": "Search pattern (regex)"},
        "path": {"type": "string", "description": "Directory to search in (default: .)"},
        "glob": {"type": "string", "description": "File glob pattern (optional)"},
    },
    "required": ["query"],
})
def search_tool(query: str, path: str = ".", glob: str = None) -> str:
    cmd = ["grep", "-r", "-n", "--color=never", query, path]
    if glob:
        cmd += ["--include", glob]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    output = result.stdout[:6000] if result.stdout else "(no matches)"
    return output


@tool("python", "Execute Python code and return the output.", {
    "type": "object",
    "properties": {
        "code": {"type": "string", "description": "Python code to execute"},
    },
    "required": ["code"],
})
def python_tool(code: str) -> str:
    result = subprocess.run(
        ["python3", "-c", code],
        capture_output=True, text=True, timeout=30,
    )
    output = result.stdout + result.stderr
    return output[:6000] if output else "(no output)"


@tool("web_fetch", "Fetch content from a URL.", {
    "type": "object",
    "properties": {
        "url": {"type": "string", "description": "URL to fetch"},
    },
    "required": ["url"],
})
def web_fetch_tool(url: str) -> str:
    import urllib.request
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "FM-Agent/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            content = resp.read(50000).decode(errors="replace")
            return content[:8000]
    except Exception as e:
        return json.dumps({"error": str(e)})

"""FM CLI client - calls fm respond."""

import subprocess
from typing import Optional


class FMClient:
    def __init__(self, model: str = "system"):
        self.model = model

    def respond(self, prompt: str, instructions: Optional[str] = None) -> str:
        cmd = ["fm", "respond", "--model", self.model, "--no-stream"]
        if instructions:
            cmd += ["--instructions", instructions]
        cmd.append(prompt)
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            raise RuntimeError(f"fm respond failed: {result.stderr.strip()}")
        return result.stdout.strip()

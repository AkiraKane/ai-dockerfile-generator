"""LLM client for generating Dockerfiles via Ollama."""

import json
import urllib.request
import urllib.error
from typing import Optional

DEFAULT_MODEL = "llama3.2"
DEFAULT_OLLAMA_URL = "http://localhost:11434"


def _strip_markdown_blocks(text: str) -> str:
    """Remove markdown code block markers from LLM output."""
    text = text.strip()
    # Remove ```dockerfile ... ``` or ``` ... ```
    if text.startswith("```"):
        # Find the first newline (after the opening ```)
        first_newline = text.find("\n")
        if first_newline != -1:
            text = text[first_newline + 1:]
        # Remove trailing ```
        if text.endswith("```"):
            text = text[:-3]
    return text.strip()


def _cleanup_for_cli(dockerfile: str) -> str:
    """Remove web-server-only directives when project is a CLI tool."""
    lines = dockerfile.split("\n")
    cleaned = []
    for line in lines:
        stripped = line.strip().upper()
        # Remove HEALTHCHECK and EXPOSE lines for CLI tools
        if stripped.startswith("HEALTHCHECK") or stripped.startswith("EXPOSE"):
            continue
        cleaned.append(line)
    return "\n".join(cleaned)


def _fix_entrypoint(dockerfile: str, entry_point: str) -> str:
    """Fix ENTRYPOINT/CMD to use the correct entry point path."""
    import re
    # Replace any ENTRYPOINT ["python", "something.py"] or CMD ["python", "something.py"]
    pattern = r'((?:ENTRYPOINT|CMD)\s*\[")python(",\s*")[^"]*("\])'
    replacement = rf'\1python\2{entry_point}\3'
    return re.sub(pattern, replacement, dockerfile)

SYSTEM_PROMPT = """You are an expert DevOps engineer specializing in writing optimal Dockerfiles.

When generating a Dockerfile, follow these best practices:
- Use multi-stage builds when appropriate to reduce final image size
- Use specific base image tags (not `latest`)
- Minimize layers by combining RUN commands
- Set appropriate WORKDIR
- Use non-root users for security
- Use COPY instead of ADD unless extracting tarballs
- Leverage build cache by ordering commands from least to most frequently changed
- Pin dependency versions

IMPORTANT RULES:
- Only add HEALTHCHECK if the application is a web server with an HTTP endpoint
- Only add EXPOSE if the application listens on a network port
- CLI tools, scripts, and batch jobs do NOT need HEALTHCHECK or EXPOSE
- Match the Python/base image version to what the project actually uses
- Set the correct ENTRYPOINT/CMD based on the actual entry point file detected

Output ONLY the Dockerfile content. No explanations, no markdown code blocks, just the raw Dockerfile.
If a Dockerfile already exists, generate an improved version."""


def generate_dockerfile(
    repo_info_prompt: str,
    model: str = DEFAULT_MODEL,
    ollama_url: str = DEFAULT_OLLAMA_URL,
    existing_dockerfile: Optional[str] = None,
    is_web_server: bool = False,
    entry_point: str = "main.py",
) -> str:
    """Generate a Dockerfile using Ollama."""
    user_prompt = f"""Analyze this repository and generate an optimal Dockerfile:

{repo_info_prompt}"""

    if existing_dockerfile:
        user_prompt += f"""

Here is the existing Dockerfile that needs improvement:
```dockerfile
{existing_dockerfile}
```

Generate an improved version with better practices."""

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "stream": False,
        "options": {
            "temperature": 0.2,
        },
    }

    try:
        req = urllib.request.Request(
            f"{ollama_url}/api/chat",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as resp:
            result = json.loads(resp.read())
            dockerfile = _strip_markdown_blocks(result["message"]["content"])
            # Post-process: remove HEALTHCHECK/EXPOSE for CLI tools
            if not is_web_server:
                dockerfile = _cleanup_for_cli(dockerfile)
            # Post-process: fix ENTRYPOINT to use correct path
            dockerfile = _fix_entrypoint(dockerfile, entry_point)
            return dockerfile
    except urllib.error.URLError as e:
        raise ConnectionError(
            f"Cannot connect to Ollama at {ollama_url}. "
            f"Make sure Ollama is running: `ollama serve`\n"
            f"Error: {e}"
        )
    except json.JSONDecodeError:
        raise RuntimeError("Invalid response from Ollama")


def check_ollama(ollama_url: str = DEFAULT_OLLAMA_URL) -> bool:
    """Check if Ollama is running."""
    try:
        req = urllib.request.Request(f"{ollama_url}/api/tags")
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status == 200
    except (urllib.error.URLError, OSError):
        return False


def list_models(ollama_url: str = DEFAULT_OLLAMA_URL) -> list[str]:
    """List available Ollama models."""
    try:
        req = urllib.request.Request(f"{ollama_url}/api/tags")
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read())
            return [m["name"] for m in data.get("models", [])]
    except (urllib.error.URLError, OSError):
        return []

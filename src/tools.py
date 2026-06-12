"""Tools available to the AI agent for building and testing Dockerfiles."""

import subprocess
import os
from pathlib import Path
from dataclasses import dataclass


@dataclass
class ToolResult:
    """Result of a tool execution."""
    success: bool
    output: str


def docker_build(context_path: str, dockerfile_path: str, tag: str = "ai-dg-test:latest") -> ToolResult:
    """Build a Docker image from a Dockerfile."""
    try:
        result = subprocess.run(
            ["docker", "build", "-f", dockerfile_path, "-t", tag, context_path],
            capture_output=True, text=True, timeout=120,
        )
        # docker build writes output to stderr, not stdout
        output = result.stdout + "\n" + result.stderr
        if result.returncode == 0:
            return ToolResult(success=True, output=output[-2000:])
        else:
            return ToolResult(success=False, output=output[-3000:])
    except subprocess.TimeoutExpired:
        return ToolResult(success=False, output="Build timed out after 120 seconds")
    except FileNotFoundError:
        return ToolResult(success=False, output="Docker not found. Is Docker installed and running?")


def docker_run(image_tag: str, timeout: int = 10) -> ToolResult:
    """Run a container and check if it starts successfully."""
    try:
        # Run with auto-remove after timeout
        result = subprocess.run(
            ["docker", "run", "--rm", "--name", "ai-dg-test", image_tag],
            capture_output=True, text=True, timeout=timeout,
        )
        if result.returncode == 0:
            return ToolResult(success=True, output=f"Container started and exited cleanly.\n{result.stdout[-500:]}")
        else:
            return ToolResult(success=False, output=f"Container failed:\n{result.stderr[-1000:]}")
    except subprocess.TimeoutExpired:
        # Timeout usually means the app is running (which is good for servers)
        # Kill the container
        subprocess.run(["docker", "rm", "-f", "ai-dg-test"], capture_output=True)
        return ToolResult(success=True, output="Container ran for the full timeout (likely a server — this is good)")
    except FileNotFoundError:
        return ToolResult(success=False, output="Docker not found")


def docker_cleanup(tag: str = "ai-dg-test:latest") -> ToolResult:
    """Remove the test image."""
    result = subprocess.run(
        ["docker", "rmi", "-f", tag], capture_output=True, text=True,
    )
    return ToolResult(success=True, output="Cleaned up test image")


def write_file(path: str, content: str) -> ToolResult:
    """Write content to a file."""
    try:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        return ToolResult(success=True, output=f"Wrote {len(content)} bytes to {path}")
    except OSError as e:
        return ToolResult(success=False, output=f"Failed to write file: {e}")


def read_file(path: str) -> ToolResult:
    """Read a file's contents."""
    try:
        content = Path(path).read_text()
        return ToolResult(success=True, output=content)
    except OSError as e:
        return ToolResult(success=False, output=f"Failed to read file: {e}")


def list_files(directory: str, max_depth: int = 2) -> ToolResult:
    """List files in a directory tree."""
    try:
        root = Path(directory)
        skip = {".git", "node_modules", "__pycache__", ".venv", "venv",
                "vendor", "target", "dist", "build", ".next"}
        lines = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in skip]
            rel = Path(dirpath).relative_to(root)
            depth = len(rel.parts)
            if depth > max_depth:
                dirnames.clear()
                continue
            for f in sorted(filenames):
                lines.append(str(rel / f))
        return ToolResult(success=True, output="\n".join(lines[:100]))
    except OSError as e:
        return ToolResult(success=False, output=f"Failed to list files: {e}")

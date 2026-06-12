"""AI Agent that generates, builds, tests, and self-heals Dockerfiles."""

import json
import urllib.request
import urllib.error
from dataclasses import dataclass, field
from pathlib import Path

from scanner import scan_repo, RepoInfo
from tools import (
    docker_build, docker_run, docker_cleanup,
    write_file, read_file, list_files, ToolResult,
)

DEFAULT_MODEL = "llama3.2"
DEFAULT_OLLAMA_URL = "http://localhost:11434"
MAX_ITERATIONS = 5

SYSTEM_PROMPT = """You are an expert DevOps AI agent. Your job is to generate a working Dockerfile for a repository.

You operate in a loop: THINK → ACT → OBSERVE → repeat.

EXACT actions you can use (use these EXACT names):
- "generate_dockerfile": Write a Dockerfile. action_input must be a string containing the full Dockerfile content.
- "build": Build the Docker image. action_input should be empty string.
- "run": Run the built container. action_input should be empty string.
- "read_file": Read a file. action_input must be the file path string.
- "list_files": List files. action_input should be empty string.
- "done": Task complete. action_input must be the final Dockerfile content string.

RULES:
1. Always start by generating a Dockerfile
2. After generating, always try to build it
3. If the build fails, analyze the error, fix the Dockerfile, and retry
4. If the build succeeds, try running the container
5. Use at most {max_iter} iterations
6. action_input must always be a STRING, never an object

CRITICAL: Respond with ONLY a single JSON object. No explanation before or after. No markdown. Just the JSON.

Example response:
{{"thought": "I will generate a Dockerfile for this Python CLI tool", "action": "generate_dockerfile", "action_input": "FROM python:3.12-slim\\nWORKDIR /app\\nCOPY . .\\nCMD [\\"python\\", \\"main.py\\"]"}}"""


@dataclass
class AgentStep:
    """One step in the agent loop."""
    iteration: int
    thought: str
    action: str
    action_input: str
    observation: str
    success: bool


@dataclass
class AgentResult:
    """Final result from the agent."""
    success: bool
    dockerfile: str
    steps: list[AgentStep] = field(default_factory=list)
    iterations: int = 0


class DockerfileAgent:
    """AI agent that generates and self-heals Dockerfiles."""

    def __init__(
        self,
        repo_path: str,
        model: str = DEFAULT_MODEL,
        ollama_url: str = DEFAULT_OLLAMA_URL,
        max_iterations: int = MAX_ITERATIONS,
        verbose: bool = False,
    ):
        self.repo_path = Path(repo_path).resolve()
        self.model = model
        self.ollama_url = ollama_url
        self.max_iterations = max_iterations
        self.verbose = verbose
        self.dockerfile_path = self.repo_path / "Dockerfile.agent"
        self.steps: list[AgentStep] = []

    def _call_llm(self, messages: list[dict]) -> str:
        """Call Ollama and return the response."""
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": 0.3},
        }
        req = urllib.request.Request(
            f"{self.ollama_url}/api/chat",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=180) as resp:
            result = json.loads(resp.read())
            return result["message"]["content"].strip()

    def _parse_action(self, response: str) -> tuple[str, str]:
        """Parse the LLM response into (action, action_input)."""
        # Try to extract JSON from the response
        text = response.strip()

        # Remove markdown code blocks
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            text = text.split("```")[1].split("```")[0].strip()

        # Find the first complete JSON object using bracket counting
        start = text.find("{")
        if start == -1:
            raise ValueError(f"No JSON found in response: {response[:200]}")

        depth = 0
        in_string = False
        escape = False
        for i in range(start, len(text)):
            c = text[i]
            if escape:
                escape = False
                continue
            if c == '\\' and in_string:
                escape = True
                continue
            if c == '"' and not escape:
                in_string = not in_string
                continue
            if in_string:
                continue
            if c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
                if depth == 0:
                    json_str = text[start:i + 1]
                    break
        else:
            raise ValueError(f"No complete JSON found in response: {response[:200]}")

        data = json.loads(json_str)

        # Normalize action names (LLM sometimes uses variations)
        action = data.get("action", "")
        action_map = {
            "create_dockerfile": "generate_dockerfile",
            "write_dockerfile": "generate_dockerfile",
            "docker_build": "build",
            "docker_run": "run",
            "read": "read_file",
            "list": "list_files",
            "finish": "done",
            "complete": "done",
        }
        action = action_map.get(action, action)

        # Normalize action_input to string
        action_input = data.get("action_input", "")
        if isinstance(action_input, dict):
            action_input = json.dumps(action_input, indent=2)

        return action, action_input, data.get("thought", "")

    def _execute_action(self, action: str, action_input: str) -> ToolResult:
        """Execute a tool action."""
        if action == "generate_dockerfile":
            return write_file(str(self.dockerfile_path), action_input)

        elif action == "build":
            return docker_build(
                context_path=str(self.repo_path),
                dockerfile_path=str(self.dockerfile_path),
            )

        elif action == "run":
            return docker_run("ai-dg-test:latest")

        elif action == "read_file":
            path = action_input.strip()
            if not path.startswith("/"):
                path = str(self.repo_path / path)
            return read_file(path)

        elif action == "list_files":
            return list_files(str(self.repo_path))

        elif action == "done":
            # Clean up test image
            docker_cleanup()
            return ToolResult(success=True, output="Agent finished")

        else:
            return ToolResult(success=False, output=f"Unknown action: {action}")

    def run(self) -> AgentResult:
        """Run the agent loop."""
        # Scan the repo first
        print(f"Scanning repository: {self.repo_path}")
        repo_info = scan_repo(str(self.repo_path))

        # Build the initial context
        context_parts = ["Repository analysis:"]
        if repo_info.languages:
            context_parts.append(f"  Languages: {', '.join(repo_info.languages)}")
        if repo_info.frameworks:
            context_parts.append(f"  Frameworks: {', '.join(repo_info.frameworks)}")
        if repo_info.entry_points:
            context_parts.append(f"  Entry points: {', '.join(repo_info.entry_points)}")
        if repo_info.is_web_server:
            context_parts.append("  Type: web server (has HTTP endpoints)")
        else:
            context_parts.append("  Type: CLI tool / script (no HTTP server)")
        context_parts.append(f"\nProject structure:\n{repo_info.tree}")
        if repo_info.dependencies:
            context_parts.append("\nDependency files:")
            context_parts.extend(repo_info.dependencies)

        # Explicit requirements
        context_parts.append("\nREQUIREMENTS:")
        if repo_info.entry_points:
            context_parts.append(f"- ENTRYPOINT must be: [\"python\", \"{repo_info.entry_points[0]}\"]")
        context_parts.append("- Use python:3.12-slim as base image")
        if not repo_info.is_web_server:
            context_parts.append("- Do NOT include HEALTHCHECK or EXPOSE (this is a CLI tool)")

        repo_context = "\n".join(context_parts)

        # Initialize conversation
        system_msg = SYSTEM_PROMPT.format(max_iter=self.max_iterations)
        messages = [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": f"Generate a working Dockerfile for this repository:\n\n{repo_context}"},
        ]

        print(f"\nAgent starting (max {self.max_iterations} iterations)...")
        print("=" * 60)

        for i in range(1, self.max_iterations + 1):
            print(f"\n--- Iteration {i}/{self.max_iterations} ---")

            # Think: call LLM
            try:
                response = self._call_llm(messages)
            except ConnectionError as e:
                return AgentResult(
                    success=False, dockerfile="", steps=self.steps,
                    iterations=i,  # type: ignore
                )
            except Exception as e:
                print(f"LLM error: {e}")
                return AgentResult(success=False, dockerfile="", steps=self.steps, iterations=i)

            # Parse action
            try:
                action, action_input, thought = self._parse_action(response)
            except (json.JSONDecodeError, ValueError) as e:
                print(f"Failed to parse LLM response: {e}")
                # Add a hint and retry
                messages.append({"role": "assistant", "content": response})
                messages.append({"role": "user", "content":
                    "Your response was not valid JSON. Please respond with exactly this format:\n"
                    '{"thought": "...", "action": "tool_name", "action_input": "..."}'})
                self.steps.append(AgentStep(
                    iteration=i, thought="Parse error", action="retry",
                    action_input="", observation=str(e), success=False,
                ))
                continue

            if self.verbose:
                print(f"Thought: {thought}")
                print(f"Action: {action}")

            # Act: execute the action
            result = self._execute_action(action, action_input)

            # Observe
            observation = result.output
            if self.verbose:
                print(f"Observation: {observation[:200]}{'...' if len(observation) > 200 else ''}")

            # Record step
            step = AgentStep(
                iteration=i, thought=thought, action=action,
                action_input=action_input[:500], observation=observation[:500],
                success=result.success,
            )
            self.steps.append(step)

            # If action is "done", we're finished
            if action == "done":
                print(f"\n✓ Agent completed in {i} iterations")
                # Read the final Dockerfile
                final_dockerfile = ""
                if self.dockerfile_path.exists():
                    final_dockerfile = self.dockerfile_path.read_text()
                return AgentResult(
                    success=True, dockerfile=final_dockerfile,
                    steps=self.steps, iterations=i,
                )

            # Feed the observation back to the LLM
            messages.append({"role": "assistant", "content": response})
            messages.append({"role": "user", "content": f"Observation from {action}:\n{observation}"})

            # Print progress
            status = "✓" if result.success else "✗"
            print(f"  {status} {action}: {thought[:80]}...")

        # Max iterations reached
        print(f"\n✗ Agent reached max iterations ({self.max_iterations})")
        docker_cleanup()
        final_dockerfile = ""
        if self.dockerfile_path.exists():
            final_dockerfile = self.dockerfile_path.read_text()
        return AgentResult(
            success=False, dockerfile=final_dockerfile,
            steps=self.steps, iterations=self.max_iterations,
        )

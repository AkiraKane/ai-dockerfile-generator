"""Tests for the AI agent."""

import os
import json
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from agent import DockerfileAgent, AgentResult
from tools import ToolResult, docker_build, write_file, read_file


def make_temp_repo(files: dict[str, str]) -> str:
    """Create a temp directory with given files."""
    tmpdir = tempfile.mkdtemp()
    for path, content in files.items():
        fp = Path(tmpdir) / path
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(content)
    return tmpdir


def test_parse_action_valid_json():
    """Test parsing valid JSON from LLM response."""
    agent = DockerfileAgent("/tmp", verbose=False)
    response = json.dumps({
        "thought": "I'll generate a Dockerfile",
        "action": "generate_dockerfile",
        "action_input": "FROM python:3.12\nCOPY . .",
    })
    action, action_input, thought = agent._parse_action(response)
    assert action == "generate_dockerfile"
    assert "FROM python:3.12" in action_input
    assert thought == "I'll generate a Dockerfile"


def test_parse_action_json_in_code_block():
    """Test parsing JSON wrapped in markdown code block."""
    agent = DockerfileAgent("/tmp", verbose=False)
    response = '```json\n{"thought": "test", "action": "build", "action_input": ""}\n```'
    action, action_input, thought = agent._parse_action(response)
    assert action == "build"


def test_parse_action_invalid():
    """Test that invalid JSON raises an error."""
    agent = DockerfileAgent("/tmp", verbose=False)
    try:
        agent._parse_action("This is not JSON at all")
        assert False, "Should have raised ValueError"
    except (ValueError, json.JSONDecodeError):
        pass


def test_execute_action_generate_dockerfile():
    """Test generating a Dockerfile via the agent."""
    tmpdir = make_temp_repo({"main.py": "print('hello')"})
    agent = DockerfileAgent(tmpdir, verbose=False)
    result = agent._execute_action("generate_dockerfile", "FROM python:3.12\nCOPY . .")
    assert result.success
    dockerfile = Path(tmpdir) / "Dockerfile.agent"
    assert dockerfile.exists()
    assert "FROM python:3.12" in dockerfile.read_text()


def test_execute_action_read_file():
    """Test reading a file via the agent."""
    tmpdir = make_temp_repo({"requirements.txt": "flask==3.0"})
    agent = DockerfileAgent(tmpdir, verbose=False)
    result = agent._execute_action("read_file", "requirements.txt")
    assert result.success
    assert "flask==3.0" in result.output


def test_execute_action_list_files():
    """Test listing files via the agent."""
    tmpdir = make_temp_repo({"main.py": "x", "README.md": "y"})
    agent = DockerfileAgent(tmpdir, verbose=False)
    result = agent._execute_action("list_files", "")
    assert result.success
    assert "main.py" in result.output


def test_execute_action_unknown():
    """Test unknown action returns error."""
    agent = DockerfileAgent("/tmp", verbose=False)
    result = agent._execute_action("nonexistent_tool", "")
    assert not result.success
    assert "Unknown action" in result.output


def test_agent_result_dataclass():
    """Test AgentResult structure."""
    result = AgentResult(success=True, dockerfile="FROM python:3.12", iterations=3)
    assert result.success
    assert result.iterations == 3
    assert result.steps == []


def test_write_file_tool():
    """Test the write_file tool."""
    tmpdir = tempfile.mkdtemp()
    path = os.path.join(tmpdir, "test.txt")
    result = write_file(path, "hello world")
    assert result.success
    assert Path(path).read_text() == "hello world"


def test_read_file_tool():
    """Test the read_file tool."""
    tmpdir = tempfile.mkdtemp()
    path = os.path.join(tmpdir, "test.txt")
    Path(path).write_text("test content")
    result = read_file(path)
    assert result.success
    assert "test content" in result.output

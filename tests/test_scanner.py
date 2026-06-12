"""Tests for the repo scanner."""

import os
import tempfile
from pathlib import Path

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from scanner import scan_repo, RepoInfo


def make_temp_repo(files: dict[str, str]) -> str:
    """Create a temp directory with given files."""
    tmpdir = tempfile.mkdtemp()
    for path, content in files.items():
        fp = Path(tmpdir) / path
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(content)
    return tmpdir


def test_detect_python():
    repo = make_temp_repo({
        "main.py": "print('hello')",
        "requirements.txt": "flask==3.0\nrequests==2.31",
    })
    info = scan_repo(repo)
    assert "Python" in info.languages
    assert "Python (pip)" in info.frameworks
    assert "main.py" in info.entry_points
    assert info.has_dockerfile is False


def test_detect_node():
    repo = make_temp_repo({
        "index.js": "console.log('hello')",
        "package.json": '{"name": "test", "dependencies": {"express": "^4.18"}}',
    })
    info = scan_repo(repo)
    assert "JavaScript" in info.languages
    assert "Node.js" in info.frameworks
    assert "index.js" in info.entry_points


def test_detect_go():
    repo = make_temp_repo({
        "main.go": 'package main\nimport "fmt"\nfunc main() { fmt.Println("hi") }',
        "go.mod": "module example.com/test",
    })
    info = scan_repo(repo)
    assert "Go" in info.languages
    assert "Go modules" in info.frameworks


def test_existing_dockerfile():
    repo = make_temp_repo({
        "app.py": "print('hello')",
        "Dockerfile": "FROM python:3.11\nCOPY . .",
    })
    info = scan_repo(repo)
    assert info.has_dockerfile is True


def test_tree_generation():
    repo = make_temp_repo({
        "src/main.py": "print('hello')",
        "README.md": "# Test",
    })
    info = scan_repo(repo)
    assert "src" in info.tree
    assert "main.py" in info.tree


def test_empty_repo():
    repo = make_temp_repo({})
    info = scan_repo(repo)
    assert info.languages == []
    assert info.frameworks == []


def test_detect_web_server():
    """Flask app should be detected as a web server."""
    repo = make_temp_repo({
        "app.py": "from flask import Flask\napp = Flask(__name__)",
        "requirements.txt": "flask==3.0",
    })
    info = scan_repo(repo)
    assert info.is_web_server is True


def test_detect_cli_tool():
    """Plain Python script is not a web server."""
    repo = make_temp_repo({
        "main.py": "print('hello')",
        "requirements.txt": "requests==2.31",
    })
    info = scan_repo(repo)
    assert info.is_web_server is False

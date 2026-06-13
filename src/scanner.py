"""Scan a repository to detect languages, frameworks, and dependencies."""

import os
from pathlib import Path
from dataclasses import dataclass, field


@dataclass
class RepoInfo:
    """Information about a scanned repository."""
    languages: list[str] = field(default_factory=list)
    frameworks: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    entry_points: list[str] = field(default_factory=list)
    has_dockerfile: bool = False
    has_docker_compose: bool = False
    has_tests: bool = False
    is_web_server: bool = False
    config_files: list[str] = field(default_factory=list)
    tree: str = ""


# Language detection by file extension
LANG_MAP = {
    ".py": "Python",
    ".js": "JavaScript",
    ".ts": "TypeScript",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".rb": "Ruby",
    ".php": "PHP",
    ".cs": "C#",
    ".cpp": "C++",
    ".c": "C",
    ".swift": "Swift",
    ".kt": "Kotlin",
}

# Framework detection by config files
FRAMEWORK_MAP = {
    "requirements.txt": "Python (pip)",
    "Pipfile": "Python (Pipenv)",
    "pyproject.toml": "Python (modern)",
    "setup.py": "Python (setuptools)",
    "package.json": "Node.js",
    "tsconfig.json": "TypeScript",
    "go.mod": "Go modules",
    "Cargo.toml": "Rust (Cargo)",
    "pom.xml": "Java (Maven)",
    "build.gradle": "Java (Gradle)",
    "Gemfile": "Ruby (Bundler)",
    "composer.json": "PHP (Composer)",
    "Gemfile.lock": "Ruby",
    "yarn.lock": "Node.js (Yarn)",
    "pnpm-lock.yaml": "Node.js (pnpm)",
    "bun.lockb": "Bun",
}

# Framework detection by import patterns
FRAMEWORK_IMPORTS = {
    "flask": "Flask",
    "django": "Django",
    "fastapi": "FastAPI",
    "express": "Express",
    "next": "Next.js",
    "react": "React",
    "vue": "Vue.js",
    "angular": "Angular",
    "spring": "Spring Boot",
    "gin": "Gin (Go)",
    "echo": "Echo (Go)",
    "rails": "Ruby on Rails",
    "laravel": "Laravel",
    "actix": "Actix (Rust)",
    "rocket": "Rocket (Rust)",
}

ENTRY_PATTERNS = {
    "Python": ["main.py", "app.py", "manage.py", "server.py", "wsgi.py", "asgi.py"],
    "JavaScript": ["index.js", "app.js", "server.js", "main.js"],
    "TypeScript": ["index.ts", "app.ts", "server.ts", "main.ts", "src/index.ts"],
    "Go": ["main.go", "cmd/main.go"],
    "Rust": ["src/main.rs"],
    "Java": ["src/main/java"],
    "Ruby": ["app.rb", "config.ru"],
    "PHP": ["index.php", "artisan"],
}


def build_tree(root: Path, max_depth: int = 3, prefix: str = "") -> str:
    """Build a text tree of the repo structure."""
    lines = []
    entries = sorted(root.iterdir(), key=lambda e: (not e.is_dir(), e.name))

    # Skip hidden dirs and common non-essential dirs
    skip = {".git", "__pycache__", "node_modules", ".venv", "venv", ".tox",
            ".mypy_cache", ".pytest_cache", "dist", "build", ".next", "target"}

    entries = [e for e in entries if e.name not in skip]

    for i, entry in enumerate(entries):
        connector = "├── " if i < len(entries) - 1 else "└── "
        lines.append(f"{prefix}{connector}{entry.name}")
        if entry.is_dir() and max_depth > 0:
            extension = "│   " if i < len(entries) - 1 else "    "
            lines.append(build_tree(entry, max_depth - 1, prefix + extension))

    return "\n".join(lines)


def detect_frameworks_from_code(root: Path, languages: list[str]) -> list[str]:
    """Detect frameworks by scanning actual import statements."""
    import re
    frameworks = set()
    scan_extensions = {".py", ".js", ".ts", ".go", ".rs", ".rb", ".php", ".java"}

    # Patterns for actual imports, not just mentions in strings/dicts
    import_patterns = {
        ".py": [r"^\s*import\s+{keyword}", r"^\s*from\s+{keyword}"],
        ".js": [r"require\s*\(\s*['\"].*{keyword}", r"import.*from\s+['\"].*{keyword}"],
        ".ts": [r"require\s*\(\s*['\"].*{keyword}", r"import.*from\s+['\"].*{keyword}"],
        ".go": [r'"{keyword}', r"^\s*import\s+.*{keyword}"],
    }

    for dirpath, _, filenames in os.walk(root):
        # Skip non-essential dirs
        parts = Path(dirpath).relative_to(root).parts
        if any(p in {".git", "node_modules", "__pycache__", ".venv", "venv",
                      "vendor", "target", "dist", "build"} for p in parts):
            continue

        for fname in filenames:
            ext = Path(fname).suffix
            if ext not in scan_extensions:
                continue

            filepath = Path(dirpath) / fname
            try:
                content = filepath.read_text(errors="ignore")[:10000]  # First 10KB
                for keyword, framework in FRAMEWORK_IMPORTS.items():
                    patterns = import_patterns.get(ext, import_patterns[".py"])
                    for pattern in patterns:
                        regex = pattern.format(keyword=re.escape(keyword))
                        if re.search(regex, content, re.MULTILINE | re.IGNORECASE):
                            frameworks.add(framework)
                            break
            except (OSError, UnicodeDecodeError):
                continue

    return sorted(frameworks)


def scan_repo(repo_path: str) -> RepoInfo:
    """Scan a repository and return structured info."""
    root = Path(repo_path).resolve()
    if not root.is_dir():
        raise ValueError(f"Not a directory: {repo_path}")

    info = RepoInfo()

    # Detect languages by file extension
    lang_counts: dict[str, int] = {}
    for dirpath, _, filenames in os.walk(root):
        parts = Path(dirpath).relative_to(root).parts
        if any(p in {".git", "node_modules", "__pycache__", ".venv", "venv", "vendor", "target", "dist", "build"} for p in parts):
            continue
        for fname in filenames:
            ext = Path(fname).suffix.lower()
            if ext in LANG_MAP:
                lang = LANG_MAP[ext]
                lang_counts[lang] = lang_counts.get(lang, 0) + 1

    # Sort by frequency, take top 3
    info.languages = [lang for lang, _ in sorted(lang_counts.items(), key=lambda x: -x[1])[:3]]

    # Detect frameworks from config files
    for config, framework in FRAMEWORK_MAP.items():
        if (root / config).exists():
            info.frameworks.append(framework)
            info.config_files.append(config)

    # Detect frameworks from code
    code_frameworks = detect_frameworks_from_code(root, info.languages)
    info.frameworks.extend(code_frameworks)
    info.frameworks = sorted(set(info.frameworks))

    # Detect if this is a web server
    web_frameworks = {"Flask", "Django", "FastAPI", "Express", "Next.js",
                      "Spring Boot", "Gin (Go)", "Echo (Go)", "Ruby on Rails",
                      "Laravel", "Actix (Rust)", "Rocket (Rust)"}
    info.is_web_server = any(f in info.frameworks for f in web_frameworks)

    # Detect entry points (check root and common subdirectories)
    for lang in info.languages:
        if lang in ENTRY_PATTERNS:
            for ep in ENTRY_PATTERNS[lang]:
                # Check at root level
                if (root / ep).exists():
                    info.entry_points.append(ep)
                # Check in src/ subdirectory
                elif (root / "src" / ep).exists():
                    info.entry_points.append(f"src/{ep}")
                # Check in app/ subdirectory
                elif (root / "app" / ep).exists():
                    info.entry_points.append(f"app/{ep}")

    # Check for existing Docker files
    info.has_dockerfile = (root / "Dockerfile").exists()
    info.has_docker_compose = (root / "docker-compose.yml").exists() or (root / "docker-compose.yaml").exists()

    # Check for tests
    test_indicators = ["tests/", "test/", "spec/", "__tests__/", "pytest.ini",
                       "jest.config.js", "jest.config.ts", ".mocharc.json", "conftest.py"]
    info.has_tests = any((root / t).exists() for t in test_indicators)

    # Build tree
    info.tree = build_tree(root)

    # Read dependency files content
    dep_files = ["requirements.txt", "package.json", "go.mod", "Cargo.toml",
                 "pom.xml", "build.gradle", "Gemfile", "composer.json", "pyproject.toml"]
    for dep_file in dep_files:
        dep_path = root / dep_file
        if dep_path.exists():
            try:
                content = dep_path.read_text()[:2000]
                info.dependencies.append(f"--- {dep_file} ---\n{content}")
            except OSError:
                pass

    return info

# Day 1: AI Dockerfile Generator

> DevOps + AI Project Series — Building intelligent infrastructure tools

An AI-powered CLI tool that scans any repository, detects its tech stack, and generates optimal Dockerfiles using a local LLM. Includes both a **one-shot LLM tool** and a **self-healing AI agent** that builds, tests, and fixes Dockerfiles automatically.

## Why This Project?

Writing Dockerfiles is repetitive and error-prone. This project demonstrates how AI can automate infrastructure boilerplate while following Docker best practices. The AI agent goes further — it actually *builds* the Dockerfile, reads errors, and self-heals until it works.

**Interview Talking Points:**
- AI-assisted developer tooling for infrastructure
- Self-healing code generation with think-act-observe loops
- Local-first AI (no data leaves your machine)
- Post-processing to enforce rules the LLM ignores
- Separation of concerns: Scanner, LLM, Tools, Agent

## Architecture

### Mode 1: LLM Tool (one-shot)
```
┌─────────┐     ┌──────────┐     ┌──────────┐     ┌────────────┐
│  Repo   │────▶│ Scanner  │────▶│  Prompt  │────▶│  Ollama    │
│         │     │ (detect  │     │ (context │     │  (local    │
│         │     │  langs,  │     │  + rules)│     │   LLM)     │
│         │     │  deps)   │     └──────────┘     └─────┬──────┘
└─────────┘     └──────────┘                           │
                                                      ▼
                                               ┌────────────┐
                                               │ Post-process│
                                               │ (fix entry, │
                                               │  strip CLI) │
                                               └─────┬──────┘
                                                     │
                                                     ▼
                                               Dockerfile ✓
```

### Mode 2: AI Agent (self-healing loop)
```
┌─────────┐     ┌──────────┐     ┌──────────────────────────────┐
│  Repo   │────▶│ Scanner  │────▶│  Agent Loop (max 5 rounds)  │
└─────────┘     └──────────┘     │                              │
                                 │  ┌─────────┐                 │
                                 │  │  THINK  │ LLM reasons     │
                                 │  └────┬────┘                 │
                                 │       │                      │
                                 │  ┌────▼────┐                 │
                                 │  │   ACT   │ Call tools       │
                                 │  │         │ (build, run...)  │
                                 │  └────┬────┘                 │
                                 │       │                      │
                                 │  ┌────▼─────┐               │
                                 │  │ OBSERVE  │ Get result     │
                                 │  └────┬─────┘               │
                                 │       │                      │
                                 │       └──── loop back ───────│
                                 └──────────────────────────────┘
                                                    │
                                                    ▼
                                              Dockerfile ✓
```

## Quick Start

### Prerequisites

```bash
# Python 3.10+
python3 --version

# Docker (for agent mode)
docker info

# Ollama — local LLM runtime (free, no API keys)
brew install ollama        # macOS
ollama pull llama3.2       # download model (~2GB)
```

### Usage

```bash
# One-shot: generate a Dockerfile
python3 src/main.py /path/to/project

# One-shot: print to stdout
python3 src/main.py /path/to/project --output -

# One-shot: dry run (no AI call, just scan)
python3 src/main.py /path/to/project --dry-run

# AI Agent: generate + build + self-heal
python3 src/main_agent.py /path/to/project --verbose

# AI Agent: limit retries
python3 src/main_agent.py /path/to/project --verbose --max-iterations 3
```

## What It Detects

| Category | Detected |
|----------|----------|
| **Languages** | Python, JavaScript, TypeScript, Go, Rust, Java, Ruby, PHP |
| **Frameworks** | Flask, Django, FastAPI, Express, Next.js, Spring Boot, Gin, Rails |
| **Package Managers** | pip, npm, yarn, pnpm, Go modules, Cargo, Maven, Gradle |
| **Entry Points** | main.py, app.py, index.js, main.go, src/main.rs |
| **Project Type** | Web server vs CLI tool (determines HEALTHCHECK/EXPOSE) |
| **Existing Config** | Dockerfile, docker-compose.yml, test suites |

## Project Structure

```
ai-dockerfile-generator/
├── src/
│   ├── main.py          # CLI: one-shot LLM tool
│   ├── main_agent.py    # CLI: AI agent with self-healing loop
│   ├── scanner.py       # Repository analysis (shared)
│   ├── llm.py           # Ollama API client (shared)
│   ├── agent.py         # Agent think-act-observe loop
│   └── tools.py         # Docker build/run, file I/O tools
├── tests/
│   ├── test_scanner.py  # Scanner tests
│   └── test_agent.py    # Agent tests
├── .github/workflows/
│   └── ci.yml           # GitHub Actions CI pipeline
├── Dockerfile           # Container for the tool itself
├── docker-compose.yml   # Includes Ollama service
├── requirements.txt
├── .gitignore
└── README.md
```

## Key Design Decisions

### 1. Post-processing over prompt engineering
Small LLMs (llama3.2) don't reliably follow complex prompts. Instead of trusting the LLM to:
- Not add HEALTHCHECK for CLI tools → `_cleanup_for_cli()` strips them
- Use the correct ENTRYPOINT path → `_fix_entrypoint()` regex replaces it
- Output clean text → `_strip_markdown_blocks()` removes code fences

**Lesson:** Validate and fix LLM output programmatically. Don't trust prompts.

### 2. Smart framework detection
The scanner detects frameworks by matching **actual import statements** (`from flask import Flask`), not just keyword presence. This prevents false positives from dictionary keys or comments.

### 3. Web server vs CLI detection
The scanner determines if the project is a web server by checking for web frameworks (Flask, Express, FastAPI, etc.). This controls whether HEALTHCHECK and EXPOSE are included.

### 4. Agent with tool use
The AI agent has access to tools (docker build, docker run, read file) and decides which to call based on the current state. This is the same pattern used by ChatGPT with code interpreter and Claude with tools.

## Tech Stack

| Component | Technology | Why |
|-----------|-----------|-----|
| Language | Python 3.10+ (stdlib only) | Zero dependencies, no supply chain risk |
| LLM Runtime | Ollama | Free, local, private, no API keys |
| Model | llama3.2 | Fast, good enough for Dockerfile generation |
| Containers | Docker | Build and test generated Dockerfiles |
| CI/CD | GitHub Actions | Free tier, standard for open source |

## Running Tests

```bash
# All tests
python3 -m pytest tests/ -v

# Scanner tests only (no Docker needed)
python3 -m pytest tests/test_scanner.py -v

# Agent tests (mocked, no Docker needed)
python3 -m pytest tests/test_agent.py -v
```

## Example Output

```
$ python3 src/main.py ./my-flask-app --dry-run

Detected:
  Languages:    Python
  Frameworks:   Flask, Python (pip)
  Entry points: app.py
  Web server:   yes
  Has Dockerfile: False

$ python3 src/main.py ./my-flask-app --output -

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 5000
HEALTHCHECK --interval=30s --timeout=5s CMD curl -f http://localhost:5000/health
CMD ["python", "app.py"]
```

## Series Progress

| Day | Project | Status |
|-----|---------|--------|
| 1 | AI Dockerfile Generator | ✓ Done |
| 2 | AI Commit Message Bot | Coming soon |
| 3 | AI Changelog Generator | Coming soon |
| ... | ... | ... |

## License

MIT

#!/usr/bin/env python3
"""AI Dockerfile Generator - Generate optimal Dockerfiles using LLM."""

import argparse
import sys
from pathlib import Path

from scanner import scan_repo, RepoInfo
from llm import generate_dockerfile, check_ollama, list_models, DEFAULT_MODEL


def format_repo_prompt(info: RepoInfo) -> str:
    """Format repo info into a prompt for the LLM."""
    parts = []

    if info.languages:
        parts.append(f"Languages: {', '.join(info.languages)}")
    if info.frameworks:
        parts.append(f"Frameworks/Tools: {', '.join(info.frameworks)}")
    if info.entry_points:
        parts.append(f"Entry points: {', '.join(info.entry_points)}")
    if info.is_web_server:
        parts.append("Type: web server (has HTTP endpoints)")
    else:
        parts.append("Type: CLI tool / script (no HTTP server)")
    if info.has_tests:
        parts.append("Has test suite: yes")
    if info.config_files:
        parts.append(f"Config files: {', '.join(info.config_files)}")

    if info.dependencies:
        parts.append("\nDependency files:")
        parts.extend(info.dependencies)

    # Explicit instructions for the LLM
    parts.append("\nREQUIREMENTS:")
    if info.entry_points:
        parts.append(f"- ENTRYPOINT must be: [\"python\", \"{info.entry_points[0]}\"]")
    parts.append("- Use python:3.12-slim as base image (not 3.9)")
    if not info.is_web_server:
        parts.append("- Do NOT include HEALTHCHECK or EXPOSE (this is a CLI tool)")

    parts.append(f"\nProject structure:\n{info.tree}")

    return "\n".join(parts)


def main():
    parser = argparse.ArgumentParser(
        description="Generate optimal Dockerfiles using AI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s .                      # Scan current dir, generate Dockerfile
  %(prog)s ./my-app --output -    # Print to stdout
  %(prog)s . --model codellama    # Use a different model
  %(prog)s . --improve            # Improve existing Dockerfile
  %(prog)s . --dry-run            # Show what would be sent to LLM
        """,
    )
    parser.add_argument("path", help="Path to the repository to scan")
    parser.add_argument("-o", "--output", default="Dockerfile",
                        help="Output file path (use '-' for stdout)")
    parser.add_argument("-m", "--model", default=DEFAULT_MODEL,
                        help=f"Ollama model to use (default: {DEFAULT_MODEL})")
    parser.add_argument("--ollama-url", default="http://localhost:11434",
                        help="Ollama API URL")
    parser.add_argument("--improve", action="store_true",
                        help="Improve existing Dockerfile")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show repo analysis without generating")
    parser.add_argument("--list-models", action="store_true",
                        help="List available Ollama models")

    args = parser.parse_args()

    # List models
    if args.list_models:
        models = list_models(args.ollama_url)
        if models:
            print("Available models:")
            for m in models:
                print(f"  - {m}")
        else:
            print("No models found. Pull one with: ollama pull llama3.2")
        return

    # Check Ollama
    if not args.dry_run and not check_ollama(args.ollama_url):
        print("Error: Ollama is not running.", file=sys.stderr)
        print("Start it with: ollama serve", file=sys.stderr)
        print(f"Or pull a model first: ollama pull {args.model}", file=sys.stderr)
        sys.exit(1)

    # Scan repo
    repo_path = Path(args.path).resolve()
    if not repo_path.is_dir():
        print(f"Error: {args.path} is not a directory", file=sys.stderr)
        sys.exit(1)

    print(f"Scanning {repo_path}...")
    info = scan_repo(str(repo_path))
    prompt = format_repo_prompt(info)

    # Show analysis
    print(f"\nDetected:")
    print(f"  Languages:    {', '.join(info.languages) or 'unknown'}")
    print(f"  Frameworks:   {', '.join(info.frameworks) or 'none detected'}")
    print(f"  Entry points: {', '.join(info.entry_points) or 'none found'}")
    print(f"  Web server:   {'yes' if info.is_web_server else 'no (CLI tool)'}")
    print(f"  Has Dockerfile: {info.has_dockerfile}")

    if args.dry_run:
        print(f"\n--- Prompt that would be sent to LLM ---\n")
        print(prompt)
        return

    # Read existing Dockerfile if improving
    existing = None
    if args.improve and info.has_dockerfile:
        existing = (repo_path / "Dockerfile").read_text()
        print(f"\nImproving existing Dockerfile...")

    # Generate
    print(f"\nGenerating Dockerfile using {args.model}...")
    try:
        dockerfile = generate_dockerfile(
            prompt, model=args.model, ollama_url=args.ollama_url,
            existing_dockerfile=existing, is_web_server=info.is_web_server,
            entry_point=info.entry_points[0] if info.entry_points else "main.py",
        )
    except ConnectionError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    # Output
    if args.output == "-":
        print(f"\n{'='*60}")
        print(dockerfile)
        print(f"{'='*60}")
    else:
        output_path = Path(args.output)
        output_path.write_text(dockerfile + "\n")
        print(f"\nDockerfile written to {output_path}")
        print(f"Review it carefully before building!")


if __name__ == "__main__":
    main()

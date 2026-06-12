#!/usr/bin/env python3
"""AI Agent that generates, builds, tests, and self-heals Dockerfiles."""

import argparse
import sys
from pathlib import Path

from agent import DockerfileAgent
from llm import check_ollama, list_models, DEFAULT_MODEL


def main():
    parser = argparse.ArgumentParser(
        description="AI Agent that generates, builds, and self-heals Dockerfiles",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s .                        # Generate, build, test, fix — full agent loop
  %(prog)s . --max-iterations 3     # Limit retries
  %(prog)s . --output Dockerfile    # Save final result to Dockerfile
  %(prog)s . --verbose              # Show agent thoughts at each step
  %(prog)s . --dry-run              # Show repo analysis only
        """,
    )
    parser.add_argument("path", help="Path to the repository")
    parser.add_argument("-o", "--output", default="Dockerfile",
                        help="Output file for the final Dockerfile (default: Dockerfile)")
    parser.add_argument("-m", "--model", default=DEFAULT_MODEL,
                        help=f"Ollama model (default: {DEFAULT_MODEL})")
    parser.add_argument("--ollama-url", default="http://localhost:11434",
                        help="Ollama API URL")
    parser.add_argument("--max-iterations", type=int, default=5,
                        help="Max agent iterations (default: 5)")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Show agent thoughts and observations")
    parser.add_argument("--dry-run", action="store_true",
                        help="Show repo analysis without running agent")

    args = parser.parse_args()

    repo_path = Path(args.path).resolve()
    if not repo_path.is_dir():
        print(f"Error: {args.path} is not a directory", file=sys.stderr)
        sys.exit(1)

    # Dry run
    if args.dry_run:
        from scanner import scan_repo
        info = scan_repo(str(repo_path))
        print(f"Languages:   {', '.join(info.languages) or 'unknown'}")
        print(f"Frameworks:  {', '.join(info.frameworks) or 'none'}")
        print(f"Entry points: {', '.join(info.entry_points) or 'none'}")
        print(f"Has Dockerfile: {info.has_dockerfile}")
        print(f"\n{info.tree}")
        return

    # Check Ollama
    if not check_ollama(args.ollama_url):
        print("Error: Ollama is not running.", file=sys.stderr)
        print("Start it with: ollama serve", file=sys.stderr)
        print(f"Pull a model: ollama pull {args.model}", file=sys.stderr)
        sys.exit(1)

    # Run the agent
    agent = DockerfileAgent(
        repo_path=str(repo_path),
        model=args.model,
        ollama_url=args.ollama_url,
        max_iterations=args.max_iterations,
        verbose=args.verbose,
    )

    result = agent.run()

    # Print summary
    print("\n" + "=" * 60)
    print(f"Result: {'SUCCESS' if result.success else 'FAILED'}")
    print(f"Iterations: {result.iterations}")
    print(f"Steps taken: {len(result.steps)}")

    if args.verbose:
        print("\nStep-by-step:")
        for step in result.steps:
            status = "✓" if step.success else "✗"
            print(f"  [{step.iteration}] {status} {step.action}: {step.thought[:60]}")

    # Save the Dockerfile
    if result.dockerfile:
        output_path = Path(args.output)
        output_path.write_text(result.dockerfile)
        print(f"\nDockerfile saved to: {output_path}")

        if not result.success:
            print("⚠ The Dockerfile may not fully work — review and fix manually")
    else:
        print("\nNo Dockerfile was generated")
        sys.exit(1)


if __name__ == "__main__":
    main()

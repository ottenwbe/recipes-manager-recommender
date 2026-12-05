# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Command Line Interface Module

Provides Click commands for common tasks.
"""

import click
import subprocess
import sys
from pathlib import Path

from recipes_recommender.app import create_app


@click.group()
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose output")
def cli(verbose: bool):
    """Recipes Recommender CLI - Manage the recommendation service."""
    if verbose:
        click.echo("Verbose mode enabled")


@cli.command()
@click.option("--host", "-H", default="0.0.0.0", help="Host to bind to")
@click.option("--port", "-p", default=5000, type=int, help="Port to bind to")
@click.option("--debug", "-d", is_flag=True, help="Enable debug mode")
@click.option("--config", "-c", type=click.Path(), help="Configuration file path")
def run(host: str, port: int, debug: bool, config: str):
    """Run the development server."""
    click.echo(f"Starting Recipes Recommender on {host}:{port}")

    # Create and configure app
    if config:
        app = create_app(config)
    else:
        app = create_app()

    # Override debug from CLI
    app.debug = debug

    # Run the server
    try:
        app.run(host=host, port=port, debug=debug)
    except KeyboardInterrupt:
        click.echo("Server stopped")
        sys.exit(0)


@cli.command()
@click.option("--cov", is_flag=True, help="Run with coverage")
@click.option("--verbose", "-v", is_flag=True, help="Run with verbose output")
@click.argument("args", nargs=-1)
def test(cov: bool, verbose: bool, args: tuple):
    """Run tests."""
    cmd = ["pytest", "tests/"]

    if cov:
        cmd.extend(["--cov=src/recipes_recommender", "--cov-report=term-missing"])
    if verbose:
        cmd.extend(["-v", "--tb=short"])

    # Add any additional args
    cmd.extend(args)

    click.echo(f"Running tests: {' '.join(cmd)}")
    sys.exit(subprocess.run(cmd).returncode)


@cli.command()
@click.option("--check", is_flag=True, help="Check formatting without applying changes")
@click.option("--diff", is_flag=True, help="Show diff of changes")
def lint(check: bool, diff: bool):
    """Run code formatting and linting."""
    errors = 0

    # Run black
    black_cmd = ["black", "src/recipes_recommender", "tests/"]
    if check:
        black_cmd.append("--check")
    if diff:
        black_cmd.append("--diff")

    click.echo("Running black...")
    result = subprocess.run(black_cmd)
    if result.returncode != 0:
        errors += 1

    # Run isort
    isort_cmd = ["isort", "src/recipes_recommender", "tests/"]
    if check:
        isort_cmd.extend(["--check-only", "--diff"])

    click.echo("Running isort...")
    result = subprocess.run(isort_cmd)
    if result.returncode != 0:
        errors += 1

    # Run flake8
    click.echo("Running flake8...")
    result = subprocess.run(["flake8", "src/recipes_recommender", "tests/"])
    if result.returncode != 0:
        errors += 1

    if errors > 0:
        click.echo(f"Linting failed with {errors} error(s)")
        sys.exit(1)
    else:
        click.echo("Linting passed")


@cli.command()
def typecheck():
    """Run type checking with mypy."""
    click.echo("Running mypy...")
    sys.exit(subprocess.run(["mypy", "src/recipes_recommender"]).returncode)


@cli.command()
@click.option("--fix", is_flag=True, help="Apply security fixes")
def security():
    """Run security checks."""
    click.echo("Running bandit...")
    bandit_cmd = ["bandit", "-r", "src/recipes_recommender"]
    if not click.confirm("Continue with security scan?", default=True):
        sys.exit(0)

    result = subprocess.run(bandit_cmd)
    sys.exit(result.returncode)


@cli.command()
@click.argument("path", type=click.Path(exists=True))
def shell(path: str):
    """Open a Python shell with the application context."""
    import code
    from recipes_recommender.app import create_app

    app = create_app()

    # Set up context
    with app.app_context():
        click.echo("Starting shell with application context...")
        click.echo("App available as 'app'")
        click.echo("Type 'exit()' or Ctrl-D to exit")

        # Add app to builtins
        import builtins

        builtins.app = app

        # Start interactive shell
        code.interact(local={"app": app})


def main():
    """Main entry point for CLI."""
    cli()


if __name__ == "__main__":
    main()

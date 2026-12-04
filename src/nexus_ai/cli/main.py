"""NEXUS-AI CLI entry point."""

from nexus_ai.cli.commands import app


def main() -> None:
    """Main CLI entry point."""
    app()


if __name__ == "__main__":
    main()

"""Provide the source and installed command-line entry point."""

import argparse


def main() -> None:
    """Explain the commands available in the foundation package."""
    parser = argparse.ArgumentParser(prog="chekad", description="Chekad performance tooling foundation")
    parser.parse_args()
    parser.print_help()


if __name__ == "__main__":
    main()

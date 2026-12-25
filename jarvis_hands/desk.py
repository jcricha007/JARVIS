"""Compatibility entry point for existing JARVIS Desk launch commands."""
from .desktop import main

if __name__ == "__main__":
    raise SystemExit(main())

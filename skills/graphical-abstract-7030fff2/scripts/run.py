#!/usr/bin/env python3
"""Thin wrapper: keeps PYTHONPATH handling out of the agent's commands."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from p2core.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())

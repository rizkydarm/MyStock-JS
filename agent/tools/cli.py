"""Headless --json CLI entrypoint for MyStockApp agent tools."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from agent.tools.dispatcher import dispatch_tool


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments, execute the requested tool, and emit JSON."""
    parser = argparse.ArgumentParser(
        prog="python -m agent.tools.cli",
        description="Execute MyStockApp agent tools headlessly with JSON I/O.",
    )
    parser.add_argument("tool_name", help="Registered MyStockApp tool name")
    parser.add_argument(
        "--json",
        dest="json_payload",
        default="{}",
        help="JSON payload string passed to the tool",
    )
    parser.add_argument(
        "--json-file",
        dest="json_file",
        default=None,
        help="Optional path to a JSON file containing tool payload",
    )
    ns = parser.parse_args(argv)

    try:
        if ns.json_file:
            raw_text = Path(ns.json_file).read_text(encoding="utf-8")
        else:
            raw_text = ns.json_payload
        payload: Any = json.loads(raw_text) if raw_text.strip() else {}
        if not isinstance(payload, dict):
            raise ValueError("Tool payload must be a JSON object")
        result = dispatch_tool(ns.tool_name, payload)
        print(json.dumps(result, indent=2, default=str))
        return 0
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"error": type(exc).__name__, "detail": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

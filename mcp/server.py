#!/usr/bin/env python3
"""
Minimal zero-dependency MCP (Model Context Protocol) stdio server for video
quality diagnostics and open video-enhancement benchmarking.

Works out of the box with Claude Desktop, Cursor, Antigravity, or any MCP 2024-11-05
client using Python 3.10+ standard library + local ffmpeg/ffprobe.

Tools exposed:
  1. inspect_video_quality  — Inspect a local video file and recommend workflow/preset
  2. compare_video_pair     — Measure resolution, bitrate, luma/contrast delta, SSIM & PSNR
  3. list_benchmark_suite   — Return the bundled 4-clip verifiable benchmark dataset & URLs
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from evaluate_pair import measure_pair  # noqa: E402
from inspect_video import inspect_file  # noqa: E402

SERVER_INFO = {
    "name": "open-video-enhancer-benchmark-mcp",
    "version": "1.0.0",
}

TOOLS = [
    {
        "name": "inspect_video_quality",
        "description": (
            "Inspect a local video file via ffprobe/ffmpeg (zero upload) to detect low resolution, "
            "heavy compression, dark exposure, or flat contrast, and recommend an enhancement preset."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Absolute or repo-relative path to the local video file.",
                }
            },
            "required": ["path"],
        },
    },
    {
        "name": "compare_video_pair",
        "description": (
            "Compare a source video against an enhanced output video using ffprobe and ffmpeg "
            "(scale factor, bitrate/size ratio, luminance & contrast change, SSIM & PSNR)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_path": {
                    "type": "string",
                    "description": "Path to original degraded source video.",
                },
                "enhanced_path": {
                    "type": "string",
                    "description": "Path to enhanced output video.",
                },
            },
            "required": ["source_path", "enhanced_path"],
        },
    },
    {
        "name": "list_benchmark_suite",
        "description": (
            "Return the verifiable 4-clip benchmark dataset (measured against 1080p masters) "
            "and public tool policy comparison from aivideoenhancer.org."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]


def _resolve_path(raw_path: str) -> Path:
    p = Path(raw_path)
    if not p.is_absolute():
        p = (REPO_ROOT / p).resolve()
    return p


def _handle_tool_call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "inspect_video_quality":
        target = _resolve_path(str(arguments.get("path", "")))
        data = inspect_file(target)
        return {"content": [{"type": "text", "text": json.dumps(data, indent=2)}]}

    if name == "compare_video_pair":
        src = _resolve_path(str(arguments.get("source_path", "")))
        enh = _resolve_path(str(arguments.get("enhanced_path", "")))
        data = measure_pair(src, enh)
        return {"content": [{"type": "text", "text": json.dumps(data, indent=2)}]}

    if name == "list_benchmark_suite":
        dataset_path = REPO_ROOT / "data" / "benchmarks.json"
        data = json.loads(dataset_path.read_text(encoding="utf-8"))
        return {"content": [{"type": "text", "text": json.dumps(data, indent=2)}]}

    raise ValueError(f"Unknown tool: {name}")


def handle_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    req_id = msg.get("id")
    method = msg.get("method", "")
    params = msg.get("params") or {}

    if method == "notifications/initialized":
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        try:
            result = _handle_tool_call(
                str(params.get("name", "")),
                dict(params.get("arguments") or {}),
            )
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "isError": True,
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                },
            }

    if req_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue

        resp = handle_message(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

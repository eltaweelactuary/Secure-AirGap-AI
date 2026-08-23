"""Thin, uniformly-failing wrapper around shelling out to an external tool."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass


@dataclass
class ToolRun:
    ok: bool
    returncode: int | None
    stdout: str
    stderr: str
    tool_missing: bool = False


def run_tool(args: list[str], timeout: int = 300) -> ToolRun:
    """Run an external CLI tool, never raising: missing binaries and timeouts
    both come back as an unsuccessful ToolRun instead of an exception, so a
    caller can turn any outcome into a CheckResult uniformly."""
    tool = args[0]
    if shutil.which(tool) is None:
        return ToolRun(
            ok=False,
            returncode=None,
            stdout="",
            stderr=f"'{tool}' is not installed or not on PATH",
            tool_missing=True,
        )
    try:
        # encoding/errors explicit: cosign and trivy both emit UTF-8 (progress
        # bars, box-drawing characters in table output, non-ASCII CVE text),
        # and `text=True` alone decodes with the platform's default codepage
        # -- cp1252 on Windows -- which raises UnicodeDecodeError on that
        # output. Found by actually running these tools, not by a mock.
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
        return ToolRun(
            ok=proc.returncode == 0,
            returncode=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout if isinstance(exc.stdout, str) else ""
        return ToolRun(
            ok=False, returncode=None, stdout=stdout, stderr=f"timed out after {timeout}s"
        )

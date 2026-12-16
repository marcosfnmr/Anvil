#!/usr/bin/env python3
"""Read-only preflight for running Anvil against a dedicated rootless Docker daemon."""

from __future__ import annotations

import argparse
import getpass
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
from typing import Callable


MIN_SUBID_RANGE = 65_536


def subordinate_id_capacity(path: Path, identities: set[str]) -> int:
    """Return the largest valid subordinate ID range for a username or UID."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return 0
    capacity = 0
    for line in lines:
        fields = line.split(":")
        if len(fields) != 3 or fields[0] not in identities:
            continue
        try:
            start, count = int(fields[1]), int(fields[2])
        except ValueError:
            continue
        if start >= 0 and count > capacity:
            capacity = count
    return capacity


def check_rootless_daemon(
    socket_path: Path,
    *,
    run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    docker_binary: str | None = None,
) -> tuple[bool, str]:
    """Query only the explicitly selected daemon and require its rootless marker."""
    docker = docker_binary or shutil.which("docker")
    if not docker:
        return False, "Docker CLI is not installed or is not on PATH"
    if not socket_path.is_socket():
        return False, f"Selected Docker socket is missing or is not a Unix socket: {socket_path}"
    try:
        result = run(
            [docker, "--host", f"unix://{socket_path}", "info", "--format", "{{json .SecurityOptions}}"],
            check=False, capture_output=True, text=True, timeout=8,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, f"Selected Docker daemon could not be queried: {type(error).__name__}"
    if result.returncode != 0:
        return False, "Selected Docker daemon query failed"
    try:
        security_options = json.loads(result.stdout)
    except (json.JSONDecodeError, TypeError):
        return False, "Selected daemon returned an invalid SecurityOptions response"
    if not isinstance(security_options, list) or not any(
        isinstance(item, str) and item.strip().casefold() == "name=rootless" for item in security_options
    ):
        return False, "Selected daemon does not report rootless in Docker SecurityOptions"
    return True, "Selected Docker daemon reports rootless"


def collect_checks(
    socket_path: Path,
    *,
    username: str,
    uid: int,
    subuid_path: Path = Path("/etc/subuid"),
    subgid_path: Path = Path("/etc/subgid"),
    which: Callable[[str], str | None] = shutil.which,
    daemon_check: Callable[[Path], tuple[bool, str]] = check_rootless_daemon,
) -> list[tuple[str, bool, str]]:
    """Collect host prerequisites without installing packages or changing daemon state."""
    checks: list[tuple[str, bool, str]] = []
    for helper in ("newuidmap", "newgidmap"):
        found = which(helper)
        checks.append((helper, bool(found), found or "not found; provided by package uidmap on Debian/Ubuntu"))
    identities = {username, str(uid)}
    for label, path in (("subuid", subuid_path), ("subgid", subgid_path)):
        capacity = subordinate_id_capacity(path, identities)
        checks.append((label, capacity >= MIN_SUBID_RANGE,
                       f"largest range for {username}/UID {uid}: {capacity} (need >= {MIN_SUBID_RANGE})"))
    daemon_ok, daemon_detail = daemon_check(socket_path)
    checks.append(("daemon", daemon_ok, daemon_detail))
    return checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--socket", type=Path,
        help="explicit rootless Docker Unix socket (defaults to $XDG_RUNTIME_DIR/docker.sock)",
    )
    args = parser.parse_args(argv)
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR")
    socket_path = args.socket or (Path(runtime_dir) / "docker.sock" if runtime_dir else None)
    if socket_path is None:
        print("FAIL socket: pass --socket or set XDG_RUNTIME_DIR", file=sys.stderr)
        return 1
    checks = collect_checks(socket_path, username=getpass.getuser(), uid=os.getuid())
    for name, passed, detail in checks:
        print(f"{'PASS' if passed else 'FAIL'} {name}: {detail}")
    print("This preflight is read-only; it does not install prerequisites or change Docker state.")
    return 0 if all(passed for _, passed, _ in checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())

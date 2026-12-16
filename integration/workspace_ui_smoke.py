"""Run the workspace browser smoke against a temporary local Anvil API."""
from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from pathlib import PureWindowsPath


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def _host_executable(value: str) -> str:
    """Translate a Windows executable path when this harness runs under WSL."""
    if os.name != "nt" and re.match(r"^[A-Za-z]:[\\/]", value):
        windows_path = PureWindowsPath(value)
        return str(Path("/mnt", windows_path.drive[0].lower(), *windows_path.parts[1:]))
    return value


def _windows_path(value: Path) -> str:
    """Translate a mounted WSL path for Windows Node/Playwright."""
    parts = value.resolve().parts
    if len(parts) >= 4 and parts[1] == "mnt" and len(parts[2]) == 1:
        return str(PureWindowsPath(f"{parts[2].upper()}:\\", *parts[3:]))
    raise ValueError(f"Cannot translate non-mounted WSL path for Windows Node: {value}")


def main() -> int:
    playwright_path = os.environ.get("ANVIL_PLAYWRIGHT_PATH")
    if not playwright_path:
        raise SystemExit("Set ANVIL_PLAYWRIGHT_PATH to the installed Playwright package")

    with tempfile.TemporaryDirectory(prefix="anvil-workspace-ui-") as temporary:
        os.environ["ANVIL_DATABASE_URL"] = f"sqlite:///{Path(temporary, 'workspace-ui.db')}"
        from main import create_app
        from models.db import create_db_and_tables, engine, protect_sqlite_database_files
        import uvicorn

        protect_sqlite_database_files(engine)
        create_db_and_tables(engine)
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", 0))
        listener.listen(128)
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(
            create_app(initialize_database=False, auth_enabled=False), log_level="warning",
        ))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        base_url = f"http://127.0.0.1:{port}"
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if server.started:
                    try:
                        with urllib.request.urlopen(f"{base_url}/api/ready", timeout=2) as response:
                            if response.status == 200:
                                break
                    except (OSError, urllib.error.URLError):
                        pass
                if not thread.is_alive():
                    raise RuntimeError("Temporary Anvil API exited before becoming ready")
                time.sleep(0.1)
            else:
                raise TimeoutError("Temporary Anvil API did not become ready")

            environment = os.environ.copy()
            environment["ANVIL_BASE_URL"] = base_url
            node_setting = os.environ.get("ANVIL_NODE", "node")
            windows_node = os.name != "nt" and bool(re.match(r"^[A-Za-z]:[\\/]", node_setting))
            if windows_node and "WSL_INTEROP" in environment:
                wslenv = [item for item in environment.get("WSLENV", "").split(":") if item]
                names = {item.split("/", 1)[0] for item in wslenv}
                wslenv.extend(name for name in (
                    "ANVIL_BASE_URL", "ANVIL_PLAYWRIGHT_PATH", "ANVIL_BROWSER_CHANNEL", "ANVIL_AXE_PATH",
                ) if name not in names)
                environment["WSLENV"] = ":".join(wslenv)
            script_path = ROOT / "integration/workspace_ui.cjs"
            subprocess.run(
                [_host_executable(node_setting),
                 _windows_path(script_path) if windows_node else str(script_path)],
                cwd=None if windows_node else ROOT,
                env=environment,
                check=True,
                timeout=180,
            )
            return 0
        finally:
            server.should_exit = True
            thread.join(timeout=15)
            listener.close()
            if thread.is_alive():
                raise TimeoutError("Temporary Anvil API did not shut down cleanly")


if __name__ == "__main__":
    raise SystemExit(main())

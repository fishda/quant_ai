from __future__ import annotations

import re
import subprocess
import sys
import time
from pathlib import Path

STREAMLIT_PORT = 8503
WEBSOCKET_PORT = 5000


def _pids_by_port(port: int) -> list[int]:
    """Get all PIDs listening on a TCP port (Windows)."""
    result = subprocess.run(
        ["netstat", "-ano", "-p", "tcp"],
        capture_output=True,
        text=True,
        check=False,
    )
    pids: set[int] = set()
    pattern = re.compile(rf":{port}\s+.*LISTENING\s+(\d+)$")
    for line in result.stdout.splitlines():
        matched = pattern.search(line.strip())
        if matched:
            pids.add(int(matched.group(1)))
    return sorted(pids)


def _kill_port_processes(port: int) -> None:
    """Kill processes occupying target port."""
    pids = _pids_by_port(port)
    if not pids:
        return
    for pid in pids:
        print(f" - terminate pid={pid} on port {port}")
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], check=False, capture_output=True)
    time.sleep(1.0)


def main() -> None:
    """One-click restart for websocket + streamlit."""
    project_root = Path(__file__).resolve().parent
    create_new_console = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)

    print("=" * 60)
    print("Quant AI Web System One-Click Restart")
    print("=" * 60)

    print("\n[0/2] Releasing ports...")
    _kill_port_processes(WEBSOCKET_PORT)
    _kill_port_processes(STREAMLIT_PORT)
    print("     Ports are clean.")

    print("\n[1/2] Starting WebSocket Server...")
    ws_proc = subprocess.Popen(
        [
            sys.executable,
            "-c",
            (
                "from src.websocket_server import get_websocket_server; "
                "s = get_websocket_server(); s.run()"
            ),
        ],
        cwd=str(project_root),
        creationflags=create_new_console,
    )
    time.sleep(2.0)
    print(f"     WebSocket Server started on port {WEBSOCKET_PORT} (pid={ws_proc.pid})")

    print("\n[2/2] Starting Streamlit Web Interface...")
    st_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            "app.py",
            "--server.port",
            str(STREAMLIT_PORT),
            "--server.address",
            "127.0.0.1",
        ],
        cwd=str(project_root),
        creationflags=create_new_console,
    )
    print(f"     Streamlit started on port {STREAMLIT_PORT} (pid={st_proc.pid})")

    print("\nServices restarted.")
    print(f"Web Interface: http://localhost:{STREAMLIT_PORT}")
    print(f"WebSocket: ws://localhost:{WEBSOCKET_PORT}")


if __name__ == "__main__":
    main()

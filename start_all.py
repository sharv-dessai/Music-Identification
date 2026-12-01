"""
Cross-Platform Single-Command Startup Script
Concurrently runs FastAPI backend and Vite frontend with unified logging.
Handles graceful shutdown (Ctrl+C) and automatic port cleanup.
"""

import os
import sys
import time
import socket
import signal
import subprocess
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"

def find_python_executable() -> str:
    """Finds the venv Python binary across Windows and Unix platforms."""
    candidates = [
        BACKEND_DIR / "venv" / "Scripts" / "python.exe",
        BACKEND_DIR / "venv" / "bin" / "python",
        ROOT_DIR / "venv" / "Scripts" / "python.exe",
        ROOT_DIR / "venv" / "bin" / "python",
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return sys.executable

def wait_for_port_available(host: str, port: int, timeout: float = 10.0):
    """Wait for a port to be released before binding."""
    start = time.time()
    while time.time() - start < timeout:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((host, port))
                return True
            except OSError:
                time.sleep(0.5)
    return False

def wait_for_server_ready(host: str, port: int, timeout: float = 25.0) -> bool:
    """Wait until backend server has started listening and accepting connections."""
    start = time.time()
    while time.time() - start < timeout:
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return True
        except (OSError, ConnectionRefusedError):
            time.sleep(0.3)
    return False

def main():
    python_bin = find_python_executable()
    is_windows = sys.platform == "win32"

    print("=" * 65)
    print("🚀 STARTING MUSIC IDENTIFICATION & LIVE KARAOKE SYSTEM 🚀")
    print("=" * 65)
    print(f" • Backend Dir : {BACKEND_DIR}")
    print(f" • Frontend Dir: {FRONTEND_DIR}")
    print(f" • Python Exec : {python_bin}")
    print("=" * 65)

    # Ensure port 8000 is clear
    wait_for_port_available("127.0.0.1", 8000, timeout=5.0)

    # 1. Start Backend FastAPI Server
    backend_cmd = [
        python_bin,
        "-m", "uvicorn",
        "main:app",
        "--host", "127.0.0.1",
        "--port", "8000",
    ]

    backend_proc = subprocess.Popen(
        backend_cmd,
        cwd=str(BACKEND_DIR),
        shell=False
    )
    print("[Backend] FastAPI server launching on http://127.0.0.1:8000 ...")

    # Wait for FastAPI to finish loading AI models and bind port 8000
    if wait_for_server_ready("127.0.0.1", 8000, timeout=20.0):
        print("[Backend] FastAPI server ready and listening on port 8000! ✔")
    else:
        print("[Backend] Note: Still starting up, proceeding with frontend...")

    # 2. Start Frontend Vite Dev Server
    frontend_cmd = ["npm", "run", "dev"]
    frontend_proc = subprocess.Popen(
        frontend_cmd,
        cwd=str(FRONTEND_DIR),
        shell=is_windows  # Shell=True allows finding npm.cmd on Windows
    )
    print("[Frontend] Vite React server launching ...")
    print("-" * 65)
    print("Press Ctrl+C at any time to shut down both servers.")
    print("-" * 65)

    def shutdown(signum=None, frame=None):
        print("\n[Shutdown] Stopping servers...")
        try:
            frontend_proc.terminate()
        except Exception:
            pass
        try:
            backend_proc.terminate()
        except Exception:
            pass
        try:
            frontend_proc.wait(timeout=3)
        except Exception:
            frontend_proc.kill()
        try:
            backend_proc.wait(timeout=3)
        except Exception:
            backend_proc.kill()
        print("[Shutdown] Completed cleanly.")
        sys.exit(0)

    # Register OS signals for graceful shutdown
    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    # Keep master process alive and monitor child processes
    try:
        while True:
            time.sleep(1)
            b_poll = backend_proc.poll()
            f_poll = frontend_proc.poll()

            if b_poll is not None:
                print(f"[Backend] Process exited with code {b_poll}")
                shutdown()
            if f_poll is not None:
                print(f"[Frontend] Process exited with code {f_poll}")
                shutdown()
    except KeyboardInterrupt:
        shutdown()

if __name__ == "__main__":
    main()

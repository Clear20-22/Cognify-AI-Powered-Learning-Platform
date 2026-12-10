#!/usr/bin/env python3
"""Start the whole Cognify-AI project with one command.

    python run.py              # backend + frontend, database from backend/.env
    python run.py --memory     # use the built-in in-memory database (no MongoDB needed)
    python run.py --setup      # (re)install Python and Node dependencies first
    python run.py --help       # all options

What it does:
  1. Creates .venv and installs requirements.txt if needed; runs `npm install` if
     frontend/node_modules is missing.
  2. Starts the FastAPI backend (uvicorn) and the Vite frontend side by side.
  3. Database: the backend connects to MongoDB Atlas using MONGODB_URI in backend/.env.
     If that is missing or unreachable, the backend falls back to its in-memory store
     (data is lost when you stop it). --memory forces the in-memory store.
  4. Waits for /health, reports which database is in use, opens the browser.
  5. Ctrl+C stops everything.

Only the Python standard library is used, so it runs before anything is installed.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
VENV = ROOT / ".venv"
IS_WIN = os.name == "nt"
HOST = "127.0.0.1"

RED, GREEN, YELLOW, CYAN, DIM, RESET = (
    ("\033[31m", "\033[32m", "\033[33m", "\033[36m", "\033[2m", "\033[0m")
    if sys.stdout.isatty() else ("",) * 6
)
if IS_WIN:
    os.system("")  # enable ANSI colours in the Windows console


def say(msg: str, color: str = CYAN) -> None:
    print(f"{color}[run]{RESET} {msg}", flush=True)


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if IS_WIN else "bin/python")


def npm() -> str:
    exe = shutil.which("npm.cmd" if IS_WIN else "npm") or shutil.which("npm")
    if not exe:
        say("Node.js / npm not found. Install Node 18+ from https://nodejs.org and try again.", RED)
        sys.exit(1)
    return exe


def run_checked(cmd: list[str], cwd: Path) -> None:
    say(" ".join(str(c) for c in cmd), DIM)
    if subprocess.call(cmd, cwd=cwd) != 0:
        say(f"Command failed: {' '.join(str(c) for c in cmd)}", RED)
        sys.exit(1)


def ensure_python_deps(force: bool) -> Path:
    py = venv_python()
    if not py.exists():
        say("Creating virtual environment in .venv ...")
        run_checked([sys.executable, "-m", "venv", str(VENV)], ROOT)
        force = True
    if force:
        say("Installing backend dependencies (requirements.txt) ...")
        run_checked([str(py), "-m", "pip", "install", "-q", "--timeout", "120", "--retries", "5",
                     "-r", "requirements.txt"], ROOT)
    return py


def ensure_node_deps(force: bool) -> None:
    if force or not (FRONTEND / "node_modules").exists():
        say("Installing frontend dependencies (npm install) ...")
        run_checked([npm(), "install", "--no-audit", "--no-fund"], FRONTEND)


def port_free(port: int) -> bool:
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex((HOST, port)) != 0


def stream(proc: subprocess.Popen, label: str, color: str) -> None:
    assert proc.stdout is not None
    for raw in iter(proc.stdout.readline, b""):
        line = raw.decode("utf-8", errors="replace").rstrip()
        if line:
            print(f"{color}{label}{RESET} {line}", flush=True)


def start(cmd: list[str], cwd: Path, env: dict, label: str, color: str) -> subprocess.Popen:
    kwargs = dict(cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if IS_WIN:
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    proc = subprocess.Popen(cmd, **kwargs)
    threading.Thread(target=stream, args=(proc, label, color), daemon=True).start()
    return proc


def stop(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    try:
        if IS_WIN:  # npm/vite spawn child processes: kill the whole tree
            subprocess.call(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=10)
    except Exception:
        proc.kill()


def wait_health(port: int, timeout: int) -> dict | None:
    url = f"http://{HOST}:{port}/health"
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(url, timeout=3) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            time.sleep(1)
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description="Run Cognify-AI (backend + frontend + database).")
    ap.add_argument("--memory", action="store_true", help="use the in-memory database instead of MongoDB")
    ap.add_argument("--setup", action="store_true", help="reinstall Python and Node dependencies first")
    ap.add_argument("--backend-port", type=int, default=8000)
    ap.add_argument("--frontend-port", type=int, default=5173)
    ap.add_argument("--no-browser", action="store_true", help="do not open the browser")
    ap.add_argument("--backend-only", action="store_true")
    ap.add_argument("--frontend-only", action="store_true")
    args = ap.parse_args()

    if sys.version_info < (3, 10):
        say("Python 3.10+ is required.", RED)
        sys.exit(1)

    want_be = not args.frontend_only
    want_fe = not args.backend_only
    py = ensure_python_deps(args.setup) if want_be else None
    if want_fe:
        ensure_node_deps(args.setup)

    for flag, port in ((want_be, args.backend_port), (want_fe, args.frontend_port)):
        if flag and not port_free(port):
            say(f"Port {port} is already in use. Stop the other program or pick another port "
                f"(--backend-port / --frontend-port).", RED)
            sys.exit(1)

    procs: list[subprocess.Popen] = []
    base_env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}

    if want_be:
        be_env = dict(base_env)
        if args.memory:
            be_env["MONGODB_URI"] = ""  # overrides backend/.env -> in-memory store
            say("Database: in-memory (data is lost when you stop).", YELLOW)
        elif not (BACKEND / ".env").exists():
            say("backend/.env not found: copy .env.example to backend/.env and fill it in. "
                "Running with the in-memory database for now.", YELLOW)
        else:
            say("Database: MongoDB from backend/.env (falls back to in-memory if unreachable).")
        procs.append(start(
            [str(py), "-m", "uvicorn", "main:app", "--host", HOST, "--port", str(args.backend_port)],
            BACKEND, be_env, "[backend ]", GREEN))

    if want_fe:
        fe_env = dict(base_env)
        fe_env["VITE_API_URL"] = f"http://{HOST}:{args.backend_port}"
        procs.append(start(
            [npm(), "run", "dev", "--", "--host", HOST, "--port", str(args.frontend_port), "--strictPort"],
            FRONTEND, fe_env, "[frontend]", CYAN))

    def shutdown(*_):
        say("Stopping ...", YELLOW)
        for p in procs:
            stop(p)
        say("Stopped.", YELLOW)
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, shutdown)

    app_url = f"http://{HOST}:{args.frontend_port}"
    if want_be:
        health = wait_health(args.backend_port, timeout=90)
        if health is None:
            say("Backend did not answer /health within 90 s. See the [backend] lines above.", RED)
        else:
            db = health.get("database") or {}
            kind = db.get("type", "unknown") if isinstance(db, dict) else str(db)
            color = GREEN if kind == "MongoDB" else YELLOW
            say(f"Backend ready: http://{HOST}:{args.backend_port}  (API docs: /docs)  database: {kind}", color)

    if want_fe:
        time.sleep(2)
        say(f"Frontend: {app_url}", GREEN)
        if not args.no_browser:
            webbrowser.open(app_url)

    say("Everything is running. Press Ctrl+C to stop.", GREEN)
    try:
        while True:
            for p in procs:
                if p.poll() is not None:
                    say(f"A process exited (code {p.returncode}). Shutting down the rest.", RED)
                    shutdown()
            time.sleep(1)
    except KeyboardInterrupt:
        shutdown()


if __name__ == "__main__":
    main()

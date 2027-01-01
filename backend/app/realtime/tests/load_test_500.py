"""Measure a 500-student live room against a deployed staging backend."""

import argparse
import asyncio
import json
import os
import statistics
import time
from pathlib import Path
import secrets
import socket
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import websockets


STUDENT_COUNT = 500
QUIZ = {
    "title": "Cognify 500-student load test",
    "questions": [{
        "question": "Select the correct option.",
        "options": ["Correct", "Incorrect"],
        "correct_answer": 0,
        "time_limit_seconds": 60,
    }],
}


def _api_request(url, token, body=None, timeout=30):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = Request(url, data=data, headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }, method="POST" if body is not None else "GET")
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except HTTPError as exc:
        raise RuntimeError(f"API request failed with HTTP {exc.code}") from exc
    except URLError as exc:
        raise RuntimeError("API request could not reach the staging service") from exc


async def _api_request_async(*args, **kwargs):
    return await asyncio.to_thread(_api_request, *args, **kwargs)


def _percentile(samples, percentile):
    ordered = sorted(samples)
    index = min(len(ordered) - 1, round((len(ordered) - 1) * percentile))
    return ordered[index]


def _load_tokens(path):
    tokens = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(tokens, list) or len(tokens) != STUDENT_COUNT:
        raise ValueError(f"Token file must contain exactly {STUDENT_COUNT} student tokens")
    if any(not isinstance(token, str) or not token.strip() for token in tokens):
        raise ValueError("Token file contains an empty or invalid token")
    if len(set(tokens)) != STUDENT_COUNT:
        raise ValueError("Token file must contain distinct student tokens")
    return tokens


async def run(base_url, teacher_token, student_tokens, concurrency, timeout):
    parsed = urlparse(base_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.path not in {"", "/"}:
        raise ValueError("Base URL must be an HTTP(S) origin without a path")
    api_base = f"{parsed.scheme}://{parsed.netloc}/api/live"
    ws_scheme = "wss" if parsed.scheme == "https" else "ws"
    ws_url = f"{ws_scheme}://{parsed.netloc}/ws/live"
    session = None
    sockets = []
    try:
        session = await _api_request_async(
            f"{api_base}/sessions", teacher_token, QUIZ, timeout
        )
        room_code = session["room_code"]
        semaphore = asyncio.Semaphore(concurrency)

        async def connect(token):
            async with semaphore:
                started = time.perf_counter()
                socket = await websockets.connect(
                    f"{ws_url}/{room_code}", open_timeout=timeout,
                    close_timeout=2, max_size=2**20, ping_interval=20, ping_timeout=timeout,
                )
                await socket.send(json.dumps({"type": "authenticate", "token": token}))
                message = json.loads(await asyncio.wait_for(socket.recv(), timeout))
                if message.get("type") != "state":
                    await socket.close()
                    raise RuntimeError(f"Socket authentication failed: {message.get('code', 'unknown')}")
                sockets.append(socket)
                return (time.perf_counter() - started) * 1000

        connect_started = time.perf_counter()
        results = await asyncio.gather(
            *(connect(token) for token in student_tokens), return_exceptions=True
        )
        failures = [result for result in results if isinstance(result, Exception)]
        latencies = [result for result in results if isinstance(result, (int, float))]
        connect_seconds = time.perf_counter() - connect_started
        if failures:
            kinds = ", ".join(sorted({type(error).__name__ for error in failures}))
            print(f"Connected students: {len(sockets)}/{STUDENT_COUNT}")
            print(f"Connect wall time: {connect_seconds:.3f}s")
            if latencies:
                print(f"Connect latency p50: {statistics.median(latencies):.1f}ms")
                print(f"Connect latency p95: {_percentile(latencies, 0.95):.1f}ms")
            raise RuntimeError(f"{len(failures)} of {STUDENT_COUNT} students failed to connect ({kinds})")

        print(f"Connected students: {len(sockets)}/{STUDENT_COUNT}", flush=True)
        print(f"Connect wall time: {connect_seconds:.3f}s", flush=True)
        print(f"Connect latency p50: {statistics.median(latencies):.1f}ms", flush=True)
        print(f"Connect latency p95: {_percentile(latencies, 0.95):.1f}ms", flush=True)

        room = await _api_request_async(
            f"{api_base}/sessions/{room_code}", teacher_token, timeout=timeout
        )
        if room.get("participant_count") != STUDENT_COUNT:
            raise RuntimeError(
                f"Expected {STUDENT_COUNT} distinct participants; server reported "
                f"{room.get('participant_count')}"
            )

        # Join deltas are expected while clients are connecting. Consume that
        # backlog before timing the next authoritative room-state broadcast,
        # as real browser clients keep their receive loop running throughout.
        async def drain_join_updates(socket):
            while True:
                try:
                    await asyncio.wait_for(socket.recv(), timeout=0.05)
                except asyncio.TimeoutError:
                    return

        await asyncio.gather(*(drain_join_updates(socket) for socket in sockets))

        started = time.perf_counter()
        await _api_request_async(
            f"{api_base}/sessions/{room_code}/advance", teacher_token, {}, timeout
        )

        async def wait_for_active_question(socket):
            while True:
                message = json.loads(await asyncio.wait_for(socket.recv(), timeout))
                state = message.get("session", {})
                if message.get("type") == "state" and state.get("status") == "active":
                    return
                if message.get("type") == "error":
                    raise RuntimeError(f"Live room broadcast failed: {message.get('code', 'unknown')}")

        delivered = await asyncio.gather(
            *(wait_for_active_question(socket) for socket in sockets), return_exceptions=True
        )
        broadcast_seconds = time.perf_counter() - started
        successes = sum(not isinstance(result, Exception) for result in delivered)
        print(f"Question broadcast delivered: {successes}/{len(sockets)} in {broadcast_seconds:.3f}s", flush=True)
        if successes != len(sockets):
            kinds = ", ".join(sorted({type(result).__name__ for result in delivered if isinstance(result, Exception)}))
            raise RuntimeError(f"Question broadcast reached {successes}/{len(sockets)} students ({kinds})")
    finally:
        await asyncio.gather(*(socket.close() for socket in sockets), return_exceptions=True)
        if session is not None:
            try:
                await _api_request_async(
                    f"{api_base}/sessions/{session['room_code']}/end",
                    teacher_token, {}, timeout,
                )
            except Exception as exc:
                print(f"Cleanup warning: room may need manual closure ({type(exc).__name__})")


async def run_local_demo(concurrency, timeout):
    """Run the same 500-socket check with isolated in-memory test identities."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    backend_path = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(backend_path))
    os.environ.update({
        "DEBUG": "false",
        "MONGODB_URI": "",
        "REDIS_URL": "",
        "GROQ_API_KEY": "",
        "GEMINI_API_KEY": "",
        "SECRET_KEY": "local-load-only-" + secrets.token_urlsafe(48),
    })

    import uvicorn
    from app.core.security import create_access_token
    from main import app

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]

    server = uvicorn.Server(uvicorn.Config(
        app, host="127.0.0.1", port=port, log_level="error", access_log=False,
        workers=1,
    ))
    server_task = asyncio.create_task(server.serve())
    try:
        for _ in range(200):
            if server.started:
                break
            if server_task.done():
                await server_task
                raise RuntimeError("Local ASGI server exited before startup")
            await asyncio.sleep(0.05)
        if not server.started:
            raise RuntimeError("Local ASGI server did not start within 10 seconds")

        store = app.state.data_store
        teacher_id = "load-test-teacher"
        await store.add_user(teacher_id, {
            "email": "load-teacher@local.invalid", "full_name": "Load Test Teacher",
            "role": "teacher", "is_active": True,
        })
        teacher_token = create_access_token({"sub": teacher_id})
        student_tokens = []
        for index in range(STUDENT_COUNT):
            student_id = f"load-test-student-{index:03d}"
            await store.add_user(student_id, {
                "email": f"{student_id}@local.invalid", "full_name": f"Load Student {index:03d}",
                "role": "student", "is_active": True,
            })
            student_tokens.append(create_access_token({"sub": student_id}))

        print("Local-only run: in-memory datastore, one Uvicorn worker, no Redis.")
        await run(f"http://127.0.0.1:{port}", teacher_token, student_tokens, concurrency, timeout)
    finally:
        server.should_exit = True
        await server_task


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", help="Staging backend origin, e.g. https://api.example.com")
    parser.add_argument("--students-file", help="JSON file containing 500 distinct student JWTs")
    parser.add_argument("--local-demo", action="store_true", help="Run locally with isolated in-memory users")
    parser.add_argument("--concurrency", type=int, default=50)
    parser.add_argument("--timeout", type=int, default=30)
    args = parser.parse_args()
    if args.concurrency < 1 or args.timeout < 1:
        parser.error("--concurrency and --timeout must be positive")
    if args.local_demo:
        if args.base_url or args.students_file:
            parser.error("--local-demo cannot be combined with --base-url or --students-file")
        asyncio.run(run_local_demo(args.concurrency, args.timeout))
        return
    if not args.base_url or not args.students_file:
        parser.error("--base-url and --students-file are required unless --local-demo is used")
    teacher_token = os.getenv("LIVE_LOAD_TEACHER_TOKEN")
    if not teacher_token:
        parser.error("Set LIVE_LOAD_TEACHER_TOKEN in the environment")
    student_tokens = _load_tokens(args.students_file)
    asyncio.run(run(args.base_url, teacher_token, student_tokens, args.concurrency, args.timeout))


if __name__ == "__main__":
    main()

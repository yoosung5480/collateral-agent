"""Loopback-only HTTP interface. No shell, no remote services or frontend dependencies."""

import argparse
import asyncio
import fcntl
import hmac
import json
import mimetypes
import os
import secrets
import signal
import threading
import webbrowser
from concurrent.futures import CancelledError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .engine import Engine

WEB = Path(__file__).parent / "static"
DEFAULT_HOME = Path.home() / ".agent-grove"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, body, status=200, mime="application/json"):
        if not isinstance(body, bytes):
            body = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'; form-action 'none'; style-src 'self' 'unsafe-inline'",
        )
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        try:
            self.serve()
        except (BrokenPipeError, ConnectionResetError, CancelledError):
            return
        except (ValueError, KeyError, RuntimeError, TypeError, OSError, TimeoutError) as exc:
            self.send(json.dumps({"error": str(exc) or "요청 시간 초과"}), 400)

    do_POST = do_GET

    def serve(self):
        service = self.server
        host = "127.0.0.1:" + str(service.server_port)
        if (
            self.headers.get("Host") != host
            or self.headers.get("Origin", "http://" + host) != "http://" + host
        ):
            return self.send("{}", 403)
        parsed = urlsplit(self.path)
        path = parsed.path
        if self.command == "GET" and path in ("/", "/style.css", "/app.js", "/icon.svg"):
            file = WEB / ("index.html" if path == "/" else path[1:])
            return self.send(file.read_bytes(), 200, mimetypes.guess_type(file.name)[0])
        if not hmac.compare_digest(
            self.headers.get("X-Grove-Key", "").encode(), service.token.encode()
        ):
            return self.send('{"error":"잠금 상태입니다. 시작 파일로 다시 여세요."}', 403)
        engine = service.engine
        if self.command == "GET" and path == "/api/state":
            params = parse_qs(parsed.query)
            coro = engine.snapshot(params.get("id", [""])[0], params.get("rev", [None])[0])
        elif self.command == "POST":
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 <= size <= 300000 or self.headers.get_content_type() != "application/json":
                return self.send("{}", 400)
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("입력 형식 오류")
            if path == "/api/project":
                coro = engine.register(data["path"])
            elif path in ("/api/run", "/api/demo"):
                coro = engine.start(data, path == "/api/demo")
            elif path == "/api/control":
                coro = engine.control(data["id"], data["action"])
            else:
                return self.send("{}", 404)
        else:
            return self.send("{}", 404)
        future = asyncio.run_coroutine_threadsafe(coro, service.loop)
        result = future.result(timeout=180)
        self.send(result if isinstance(result, str) else json.dumps(result))


async def main():
    parser = argparse.ArgumentParser(description="Agent Grove")
    parser.add_argument("--home", type=Path, default=DEFAULT_HOME)
    parser.add_argument("--port", type=int, default=43821)
    parser.add_argument("--project", action="append", default=[])
    parser.add_argument("--open", action="store_true", dest="show")
    parser.add_argument("--demo", action="store_true", help="Run sample if history is empty")
    args = parser.parse_args()
    os.umask(0o077)
    root = args.home.expanduser().resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = (root / "grove.lock").open("a+")
    urlfile = root / "launch.url"
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        if args.show and urlfile.exists():
            url = urlfile.read_text()
            if url.startswith("http://127.0.0.1:"):
                webbrowser.open(url)
                return
        raise SystemExit("이 관리 폴더에서 이미 실행 중입니다.") from None
    engine = Engine(root)
    for path in args.project:
        await engine.register(path)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.engine = engine
    server.token = secrets.token_urlsafe(32)
    server.loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        server.loop.add_signal_handler(sig, stop.set)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/#{server.token}"
    urlfile.write_text(url)
    urlfile.chmod(0o600)
    print(
        f"Agent Grove · http://127.0.0.1:{server.server_port}/\n접속 주소 파일 {urlfile}\n종료 Ctrl+C",
        flush=True,
    )
    if args.demo and not engine.runs:
        await engine.start({}, True)
    if args.show:
        webbrowser.open(url)
    await stop.wait()
    await asyncio.to_thread(server.shutdown)
    engine.changed.set()
    server.server_close()
    jobs = list(engine.jobs.values())
    for job in jobs:
        job.cancel()
    await asyncio.gather(*jobs, return_exceptions=True)
    urlfile.unlink(missing_ok=True)
    lock.close()


if __name__ == "__main__":
    asyncio.run(main())

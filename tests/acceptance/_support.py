"""Gemeinsame Hilfen für die Akzeptanztests (nur Standardbibliothek)."""

from __future__ import annotations

import json
import os
import pty
import select
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
HARNESS = REPO / "tests" / "harness"
UX_FIXTURES = REPO / "tests" / "fixtures" / "ux"
ACC_FIXTURES = REPO / "tests" / "fixtures" / "acceptance"
TEMP_ROOT = REPO / "scratch" / "tmp"

if str(HARNESS) not in sys.path:
    sys.path.insert(0, str(HARNESS))


@contextmanager
def workdir(prefix: str = "work"):
    TEMP_ROOT.mkdir(parents=True, exist_ok=True)
    base = Path(tempfile.mkdtemp(prefix=f"{prefix}-", dir=TEMP_ROOT))
    (base / "home").mkdir()
    (base / "config").mkdir()
    try:
        yield base
    finally:
        shutil.rmtree(base, ignore_errors=True)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def fixture_ux(name: str):
    return load_json(UX_FIXTURES / name)


def fixture_acc(name: str):
    return load_json(ACC_FIXTURES / name)


def parse_single_json(text: str):
    stripped = text.strip()
    assert stripped, "kein JSON auf stdout"
    decoder = json.JSONDecoder()
    obj, index = decoder.raw_decode(stripped)
    rest = stripped[index:].strip()
    assert rest == "", f"mehr als ein JSON-Objekt: Rest {rest!r}"
    assert isinstance(obj, dict), f"JSON ist kein Objekt: {type(obj).__name__}"
    return obj


def _set_winsize(fd: int) -> None:
    try:
        import fcntl
        import struct
        import termios

        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 240, 0, 0))
    except OSError:
        pass


def _drain(fd: int, buf: bytearray) -> bool:
    try:
        chunk = os.read(fd, 65536)
    except (BlockingIOError, InterruptedError):
        return True
    except OSError:
        return False
    if not chunk:
        return False
    buf.extend(chunk)
    return True


def run_cli(
    args: list[str],
    base_url: str,
    *,
    tty: bool = False,
    env_extra: dict[str, str] | None = None,
    home: Path | None = None,
    xdg_config: Path | None = None,
    state_dir: Path | None = None,
    heute: str = "2026-12-23",
    timeout: int = 30,
) -> subprocess.CompletedProcess:
    TEMP_ROOT.mkdir(parents=True, exist_ok=True)
    auto_base = None
    if home is None:
        auto_base = Path(tempfile.mkdtemp(prefix="run-", dir=TEMP_ROOT))
        home = auto_base / "home"
        home.mkdir()
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    if xdg_config is None:
        xdg_config = home / ".config"
    xdg_config = Path(xdg_config)
    xdg_config.mkdir(parents=True, exist_ok=True)

    net_log_fd, net_log_path = tempfile.mkstemp(prefix="net-", dir=TEMP_ROOT)
    os.close(net_log_fd)
    os.unlink(net_log_path)

    env = os.environ.copy()
    for key in list(env):
        if key.startswith("STROMGEDACHT_"):
            del env[key]
    env["HOME"] = str(home)
    env["XDG_CONFIG_HOME"] = str(xdg_config)
    env["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(SRC), str(HARNESS), env.get("PYTHONPATH", "")) if part
    )
    env["ACCEPTANCE_SANDBOX"] = "1"
    env["ACCEPTANCE_NET_LOG"] = net_log_path
    env["PYTHONUNBUFFERED"] = "1"
    env["TERM"] = "dumb"
    env["COLUMNS"] = "240"
    env["LINES"] = "40"
    env["STROMGEDACHT_BASE_URL"] = base_url
    env["STROMGEDACHT_HEUTE"] = heute
    if state_dir is not None:
        env["STROMGEDACHT_STATE_DIR"] = str(state_dir)
    if env_extra:
        env.update(env_extra)

    cmd = [sys.executable, "-m", "stromgedacht", *args]
    try:
        if tty:
            master, slave = pty.openpty()
            _set_winsize(slave)
            proc = subprocess.Popen(
                cmd,
                stdin=slave,
                stdout=slave,
                stderr=subprocess.PIPE,
                cwd=str(REPO),
                env=env,
                close_fds=True,
            )
            os.close(slave)
            os.set_blocking(master, False)
            out = bytearray()
            err = bytearray()
            open_fds = [master, proc.stderr.fileno()]
            while True:
                if not open_fds:
                    break
                try:
                    ready, _, _ = select.select(open_fds, [], [], 0.05)
                except (OSError, ValueError):
                    ready = []
                for fd in ready:
                    if not _drain(fd, out if fd == master else err):
                        if fd in open_fds:
                            open_fds.remove(fd)
                if proc.poll() is not None:
                    deadline = time.monotonic() + 0.3
                    while open_fds and time.monotonic() < deadline:
                        try:
                            ready, _, _ = select.select(open_fds, [], [], 0.02)
                        except (OSError, ValueError):
                            ready = []
                        if not ready:
                            break
                        for fd in ready:
                            if not _drain(fd, out if fd == master else err):
                                if fd in open_fds:
                                    open_fds.remove(fd)
                    break
            proc.wait(timeout=timeout)
            try:
                os.close(master)
            except OSError:
                pass
            proc.stderr.close()
            result = subprocess.CompletedProcess(
                cmd,
                proc.returncode,
                out.decode("utf-8", "replace"),
                err.decode("utf-8", "replace"),
            )
        else:
            result = subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                cwd=str(REPO),
                env=env,
                timeout=timeout,
            )
        try:
            net_log = Path(net_log_path).read_text(encoding="utf-8").strip()
        except OSError:
            net_log = ""
        assert not net_log, f"Tool hat fremde Hosts kontaktiert: {net_log}"
        return result
    finally:
        try:
            os.unlink(net_log_path)
        except OSError:
            pass
        if auto_base is not None:
            shutil.rmtree(auto_base, ignore_errors=True)


def json_response(
    payload,
    status: int = 200,
    content_type: str = "application/json; charset=utf-8",
):
    if isinstance(payload, bytes):
        body = payload
    elif isinstance(payload, str):
        body = payload.encode("utf-8")
    else:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return status, {"Content-Type": content_type}, body


class StubServer:
    """Kleiner HTTP-Stub; Responder liefert (status, headers, body)."""

    def __init__(self, responder):
        self.responder = responder
        self.requests: list[dict] = []
        self.base_url = ""
        self._httpd: ThreadingHTTPServer | None = None
        self._thread = None

    def __enter__(self) -> "StubServer":
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def _run(self):
                parts = urlsplit(self.path)
                params = {
                    key: values[0]
                    for key, values in parse_qs(
                        parts.query, keep_blank_values=True
                    ).items()
                }
                record = {
                    "method": self.command,
                    "path": parts.path,
                    "query": parts.query,
                    "params": params,
                }
                stub.requests.append(record)
                status, headers, body = stub.responder(
                    self.command, parts.path, params, record
                )
                if isinstance(body, str):
                    body = body.encode("utf-8")
                self.send_response(status)
                for key, value in headers.items():
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if self.command != "HEAD":
                    try:
                        self.wfile.write(body)
                    except BrokenPipeError:
                        pass

            do_GET = _run
            do_POST = _run
            do_PUT = _run
            do_HEAD = _run

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._httpd.daemon_threads = True
        port = self._httpd.server_address[1]
        self.base_url = f"http://127.0.0.1:{port}"
        import threading

        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)


@contextmanager
def ux_fake_server():
    from fake_server import FakeServer
    from ux_spec import parse

    spec = parse(REPO / "docs" / "UX.md")
    with FakeServer(spec, REPO) as server:
        yield server

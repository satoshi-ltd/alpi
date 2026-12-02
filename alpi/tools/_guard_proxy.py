from __future__ import annotations

import selectors
import socket
import socketserver
import threading
from typing import Callable
from urllib.parse import urlsplit

Verify = Callable[[str], tuple[bool, str, list[str]]]

_HEAD_MAX = 256 * 1024
_CONNECT_TIMEOUT_S = 10
_HOP_BY_HOP = ("connection", "keep-alive", "proxy-connection", "proxy-authorization")


class _Refused(Exception):
    def __init__(self, status: str, reason: str) -> None:
        super().__init__(reason)
        self.status = status
        self.reason = reason


_CLIENT_HEAD_TIMEOUT_S = 30.0


def _read_head(sock: socket.socket, buffered: bytes = b"") -> tuple[list[str], bytes]:
    data = buffered
    while b"\r\n\r\n" not in data:
        if len(data) > _HEAD_MAX:
            raise _Refused("431 Request Header Fields Too Large", "header block too large")
        chunk = sock.recv(65536)
        if not chunk:
            raise ConnectionError("closed before the header block ended")
        data += chunk
    head, _, rest = data.partition(b"\r\n\r\n")
    return head.decode("latin-1").split("\r\n"), rest


def _write_head(sock: socket.socket, lines: list[str]) -> None:
    kept = [line for line in lines[1:] if line.split(":", 1)[0].strip().lower() not in _HOP_BY_HOP]
    sock.sendall("\r\n".join([lines[0], *kept, "Connection: close", "", ""]).encode("latin-1"))


def _header(lines: list[str], name: str) -> str | None:
    for line in lines[1:]:
        key, _, value = line.partition(":")
        if key.strip().lower() == name:
            return value.strip()
    return None


def _dial(addresses: list[str], port: int) -> socket.socket:
    for address in addresses:
        try:
            upstream = socket.create_connection((address, port), timeout=_CONNECT_TIMEOUT_S)
        except OSError:
            continue
        upstream.settimeout(None)
        return upstream
    raise _Refused("502 Bad Gateway", "no verified address answered")


def _splice(client: socket.socket, upstream: socket.socket, *, both_ways: bool) -> None:
    with selectors.DefaultSelector() as ready:
        ready.register(client, selectors.EVENT_READ, upstream)
        ready.register(upstream, selectors.EVENT_READ, client)
        while True:
            for key, _ in ready.select():
                if key.fileobj is client and not both_ways:
                    return
                data = key.fileobj.recv(65536)
                if not data:
                    return
                key.data.sendall(data)


def _forward_body(client: socket.socket, upstream: socket.socket, length: int, buffered: bytes) -> None:
    upstream.sendall(buffered[:length])
    left = length - len(buffered)
    while left > 0:
        chunk = client.recv(min(65536, left))
        if not chunk:
            raise ConnectionError("closed before the request body ended")
        upstream.sendall(chunk)
        left -= len(chunk)


def _relay_request(client: socket.socket, verify: Verify) -> None:
    client.settimeout(_CLIENT_HEAD_TIMEOUT_S)
    lines, rest = _read_head(client)
    client.settimeout(None)
    try:
        method, target, _version = lines[0].split(" ", 2)
    except ValueError:
        raise _Refused("400 Bad Request", "malformed request line") from None
    tunnel = method.upper() == "CONNECT"
    url = f"https://{target}" if tunnel else target
    try:
        parts = urlsplit(url)
        port = parts.port or (443 if tunnel else 80)
    except ValueError:
        raise _Refused("400 Bad Request", "malformed target") from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise _Refused("400 Bad Request", "unsupported target")
    ok, reason, addresses = verify(url)
    if not ok or not addresses:
        raise _Refused("403 Forbidden", reason or "refused")
    if not tunnel and _header(lines, "transfer-encoding") is not None:
        raise _Refused("501 Not Implemented", "chunked request bodies are not relayed")
    declared = _header(lines, "content-length") or "0"
    if not (declared.isascii() and declared.isdigit()):
        raise _Refused("400 Bad Request", "malformed content-length")
    length = int(declared)
    with _dial(addresses, port) as upstream:
        if tunnel:
            client.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            upstream.sendall(rest)
            _splice(client, upstream, both_ways=True)
            return
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query
        _write_head(upstream, [f"{method} {path} HTTP/1.1", *lines[1:]])
        _forward_body(client, upstream, length, rest)
        answer, rest = _read_head(upstream)
        while answer[0].split(" ", 2)[1:2] in (["100"], ["102"], ["103"]):
            client.sendall(("\r\n".join(answer) + "\r\n\r\n").encode("latin-1"))
            answer, rest = _read_head(upstream, rest)
        _write_head(client, answer)
        client.sendall(rest)
        # One request per connection: the browser reuses a proxy connection for other hosts, and bytes spliced on would reach this upstream unverified.
        _splice(client, upstream, both_ways=False)


class GuardProxy:
    def __init__(self, verify: Verify) -> None:
        class Handler(socketserver.BaseRequestHandler):
            def handle(self) -> None:
                try:
                    _relay_request(self.request, verify)
                except _Refused as refused:
                    body = f"refused: {refused.reason}\n".encode()
                    head = f"HTTP/1.1 {refused.status}\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n"
                    try:
                        self.request.sendall(head.encode("latin-1") + body)
                    except OSError:
                        pass
                except (OSError, ValueError):
                    pass

        class Server(socketserver.ThreadingTCPServer):
            daemon_threads = True
            block_on_close = False
            allow_reuse_address = True

        self._server = Server(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()

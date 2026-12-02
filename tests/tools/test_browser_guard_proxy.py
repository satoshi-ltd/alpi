from __future__ import annotations

import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit

import pytest

from alpi.tools import _guard_proxy, browser

pytestmark = pytest.mark.integration

EMBEDS = {
    "iframe": "<iframe src='{src}'></iframe>",
    "image": "<img src='{src}'>",
    "fetch": "<script>fetch('{src}').catch(() => 0)</script>",
}
REFUSED = (False, "stub guard", [])


class Site(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    hits: list[str] = []
    bodies: list[bytes] = []

    def log_message(self, *args) -> None:
        pass

    def reply(self, status: int, body: str = "", headers=()) -> None:
        raw = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(raw)))
        for key, value in headers:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self) -> None:
        Site.hits.append(self.path)
        Site.bodies.append(self.rfile.read(int(self.headers["Content-Length"])))
        self.reply(200, "stored")

    def do_GET(self) -> None:
        target = urlsplit(self.path)
        query = {key: values[0] for key, values in parse_qs(target.query).items()}
        Site.hits.append(target.path)
        if target.path == "/bounce":
            self.reply(302, headers=[("Location", query["to"])])
        elif target.path == "/embed":
            src = "/bounce?to=" + quote(query["to"], safe="")
            self.reply(200, "<html><head><title>Embed</title></head><body><h1>Host page</h1>" + EMBEDS[query["kind"]].format(src=src) + "</body></html>")
        elif target.path == "/socket":
            self.reply(200, f"<html><body><h1>Socket page</h1><script>new WebSocket('{query['to']}')</script></body></html>")
        elif target.path == "/rtc":
            self.reply(200, "<html><body><h1>Call page</h1><script>const pc = new RTCPeerConnection({iceServers: [{urls: '" + query["to"] + "'}]});"
                       "pc.createDataChannel('x'); pc.createOffer().then(o => pc.setLocalDescription(o))</script></body></html>")
        else:
            self.reply(200, "<html><head><title>Reached</title></head><body><h1>SECRET</h1></body></html>")


@pytest.fixture
def served():
    Site.hits, Site.bodies = [], []
    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture
def surf(served, tmp_path, monkeypatch):
    tools: list = []

    def start(*, allow_local: bool):
        home = tmp_path / "home"
        home.mkdir()
        workspace = tmp_path / "workspace"
        workspace.mkdir()
        (home / "config.yaml").write_text(f"workspace: {json.dumps(str(workspace))}\ntools:\n  browser:\n    allow_local: {json.dumps(allow_local)}\n")
        monkeypatch.setenv("ALPI_HOME", str(home))
        monkeypatch.setattr(browser, "get_home", lambda: home)
        monkeypatch.setattr(browser, "HUMAN_TYPING", False)
        tools.append(browser.Browser())
        return lambda url: tools[0].run(action="navigate", url=url)

    try:
        yield start
    finally:
        for tool in tools:
            tool.run(action="logout")


def public_name(monkeypatch, host: str) -> None:
    check, pin = browser.check_url, browser.resolve_and_pin
    monkeypatch.setattr(browser, "check_url", lambda url, **kw: (True, "") if urlsplit(url).hostname == host else check(url, **kw))
    monkeypatch.setattr(
        browser, "resolve_and_pin",
        lambda url, **kw: (True, "", host, ["127.0.0.1"]) if urlsplit(url).hostname == host else pin(url, **kw),
    )


def settled(path: str, wait: float = 5.0) -> None:
    deadline = time.monotonic() + wait
    while path not in Site.hits and time.monotonic() < deadline:
        time.sleep(0.05)
    assert path in Site.hits
    time.sleep(0.6)


def entry(kind: str, origin: str, target: str) -> str:
    to = quote(target, safe="")
    return f"{origin}/bounce?to={to}" if kind == "navigation" else f"{origin}/embed?kind={kind}&to={to}"


@pytest.mark.parametrize("kind", ["navigation", "iframe", "image", "fetch"])
def test_a_redirect_to_an_address_the_guard_refuses_is_never_followed(surf, served, monkeypatch, kind) -> None:
    navigate = surf(allow_local=True)
    check, pin = browser.check_url, browser.resolve_and_pin
    monkeypatch.setattr(browser, "check_url", lambda url, **kw: (False, "stub guard") if "/forbidden" in url else check(url, **kw))
    monkeypatch.setattr(browser, "resolve_and_pin", lambda url, **kw: (False, "stub guard", None, []) if "/forbidden" in url else pin(url, **kw))
    origin = f"http://127.0.0.1:{served}"
    result = navigate(entry(kind, origin, f"{origin}/forbidden"))
    settled("/bounce")
    assert "/forbidden" not in Site.hits
    assert "SECRET" not in result.output


@pytest.mark.parametrize("kind", ["navigation", "iframe", "image", "fetch"])
def test_a_redirect_from_a_public_site_to_loopback_is_never_followed(surf, served, monkeypatch, kind) -> None:
    navigate = surf(allow_local=False)
    public_name(monkeypatch, "public.localhost")
    result = navigate(entry(kind, f"http://public.localhost:{served}", f"http://127.0.0.1:{served}/secret"))
    settled("/bounce")
    assert "/secret" not in Site.hits
    assert "SECRET" not in result.output


def test_a_redirect_between_allowed_addresses_is_followed(surf, served) -> None:
    navigate = surf(allow_local=True)
    origin = f"http://127.0.0.1:{served}"
    result = navigate(entry("navigation", origin, f"{origin}/landing"))
    assert result.ok, result.error
    assert "SECRET" in result.output
    assert Site.hits == ["/bounce", "/landing"]


def test_a_name_that_answers_loopback_when_the_browser_connects_is_not_reached(surf, served, monkeypatch) -> None:
    navigate = surf(allow_local=False)
    check, resolve = browser.check_url, socket.getaddrinfo
    monkeypatch.setattr(browser, "check_url", lambda url, **kw: (True, "") if "rebind.localhost" in url else check(url, **kw))
    monkeypatch.setattr(
        socket, "getaddrinfo",
        lambda host, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))] if host == "rebind.localhost" else resolve(host, *a, **kw),
    )
    result = navigate(f"http://rebind.localhost:{served}/secret")
    time.sleep(0.6)
    assert Site.hits == []
    assert "SECRET" not in result.output


def test_the_browser_connects_to_the_address_the_guard_verified(surf, served, monkeypatch) -> None:
    navigate = surf(allow_local=False)
    public_name(monkeypatch, "verified-elsewhere.invalid")
    result = navigate(f"http://verified-elsewhere.invalid:{served}/landing")
    assert result.ok, result.error
    assert "SECRET" in result.output


def test_a_link_local_address_is_asked_of_the_guard_not_dialled_by_the_browser(surf, monkeypatch) -> None:
    navigate = surf(allow_local=False)
    asked: list[str] = []
    pin = browser.resolve_and_pin
    monkeypatch.setattr(browser, "check_url", lambda url, **kw: (True, ""))
    monkeypatch.setattr(browser, "resolve_and_pin", lambda url, **kw: asked.append(url) or pin(url, **kw))
    result = navigate("http://169.254.169.254/latest/meta-data/")
    assert "http://169.254.169.254/latest/meta-data/" in asked
    assert "refused: private/link-local ip 169.254.169.254" in result.output


def test_a_websocket_to_loopback_from_a_public_page_is_not_opened(surf, served, monkeypatch) -> None:
    navigate = surf(allow_local=False)
    public_name(monkeypatch, "public.localhost")
    navigate(f"http://public.localhost:{served}/socket?to=" + quote(f"ws://127.0.0.1:{served}/ws", safe=""))
    settled("/socket")
    assert Site.hits == ["/socket"]


def test_a_page_cannot_send_webrtc_datagrams_around_the_guard(surf, served, monkeypatch) -> None:
    listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    listener.bind(("127.0.0.1", 0))
    listener.settimeout(2.0)
    navigate = surf(allow_local=False)
    public_name(monkeypatch, "public.localhost")
    try:
        navigate(f"http://public.localhost:{served}/rtc?to=" + quote(f"stun:127.0.0.1:{listener.getsockname()[1]}", safe=""))
        settled("/rtc")
        with pytest.raises(socket.timeout):
            listener.recvfrom(2048)
    finally:
        listener.close()


@pytest.fixture
def proxy(served):
    def verify(url: str):
        host = urlsplit(url).hostname
        return (True, "", ["127.0.0.1"]) if host == "allowed.invalid" else REFUSED

    running = _guard_proxy.GuardProxy(verify)
    try:
        yield running
    finally:
        running.close()


def exchange(proxy, payload: bytes, *, then: bytes = b"", after: bytes = b"\r\n\r\n") -> bytes:
    with socket.create_connection(("127.0.0.1", int(proxy.url.rsplit(":", 1)[1])), timeout=5) as client:
        client.sendall(payload)
        answer = b""
        while True:
            try:
                chunk = client.recv(65536)
            except ConnectionError:
                return answer
            if not chunk:
                return answer
            answer += chunk
            if then and answer.endswith(after):
                client.sendall(then)
                then = b""


def test_the_proxy_dials_the_verified_address_for_a_plain_request_and_a_tunnel(proxy, served) -> None:
    plain = exchange(proxy, f"GET http://allowed.invalid:{served}/plain HTTP/1.1\r\nHost: allowed.invalid:{served}\r\n\r\n".encode())
    assert plain.startswith(b"HTTP/1.0 200") or plain.startswith(b"HTTP/1.1 200")
    assert b"SECRET" in plain
    tunnelled = exchange(
        proxy, f"CONNECT allowed.invalid:{served} HTTP/1.1\r\nHost: allowed.invalid:{served}\r\n\r\n".encode(),
        then=b"GET /tunnelled HTTP/1.1\r\nHost: allowed.invalid\r\nConnection: close\r\n\r\n",
    )
    assert tunnelled.startswith(b"HTTP/1.1 200 Connection established")
    assert b"SECRET" in tunnelled
    assert Site.hits == ["/plain", "/tunnelled"]


def test_the_proxy_refuses_a_target_the_guard_refuses_without_dialling(proxy, served) -> None:
    for request in (f"GET http://127.0.0.1:{served}/plain HTTP/1.1\r\n\r\n", f"CONNECT 127.0.0.1:{served} HTTP/1.1\r\n\r\n"):
        answer = exchange(proxy, request.encode())
        assert answer.startswith(b"HTTP/1.1 403")
        assert b"refused: stub guard" in answer
    assert Site.hits == []


def test_a_second_request_on_a_proxy_connection_never_reaches_the_first_upstream() -> None:
    received: list[bytes] = []
    listener = socket.create_server(("127.0.0.1", 0))
    port = listener.getsockname()[1]

    def keeps_the_connection_open() -> None:
        upstream, _ = listener.accept()
        upstream.settimeout(1.0)
        with upstream:
            received.append(upstream.recv(65536))
            upstream.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
            try:
                received.append(upstream.recv(65536))
            except socket.timeout:
                pass

    serving = threading.Thread(target=keeps_the_connection_open, daemon=True)
    serving.start()
    running = _guard_proxy.GuardProxy(lambda url: (True, "", ["127.0.0.1"]))
    try:
        answer = exchange(
            running, f"GET http://first.invalid:{port}/first HTTP/1.1\r\nHost: first.invalid\r\n\r\n".encode(),
            then=f"GET http://second.invalid:{port}/second HTTP/1.1\r\nHost: second.invalid\r\nCookie: for=second\r\n\r\n".encode(),
            after=b"ok",
        )
        serving.join(5)
    finally:
        running.close()
        listener.close()
    assert answer.endswith(b"ok")
    assert b"/first" in received[0]
    assert not any(b"second" in chunk for chunk in received)


def test_a_request_body_reaches_the_site_whole_and_a_chunked_one_is_refused(proxy, served) -> None:
    head = f"POST http://allowed.invalid:{served}/store HTTP/1.1\r\nHost: allowed.invalid:{served}\r\n"
    stored = exchange(proxy, (head + "Content-Length: 11\r\n\r\nhello=world").encode())
    assert b"stored" in stored
    assert Site.bodies == [b"hello=world"]
    chunked = exchange(proxy, (head + "Transfer-Encoding: chunked\r\n\r\n5\r\nhello\r\n0\r\n\r\n").encode())
    assert chunked.startswith(b"HTTP/1.1 501")
    negative = exchange(proxy, (head + "Content-Length: -4\r\n\r\nhello=world").encode())
    assert negative.startswith(b"HTTP/1.1 400")
    assert Site.hits == ["/store"]

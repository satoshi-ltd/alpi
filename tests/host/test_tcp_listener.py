"""Host TCP listener (WebSocket) bind policy. Auto-detect prefers
Tailscale then private LAN; the operator may override with a private
hostname / VPN name, and a public IP only with an explicit opt-in.
Loopback / unspecified are always refused."""

from __future__ import annotations

import asyncio
import json
import shutil
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
import websockets

from alpi.host import server as host_server
from alpi.host import tailscale as ts


@pytest.fixture
def short_tmp() -> Path:
    d = Path(tempfile.mkdtemp(prefix="alp-host-tcp-", dir="/tmp"))
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_is_tailscale_ip_accepts_cgnat_range() -> None:
    assert ts.is_tailscale_ip("100.64.0.1")
    assert ts.is_tailscale_ip("100.86.43.12")
    assert ts.is_tailscale_ip("100.127.255.254")


def test_is_tailscale_ip_rejects_other_addresses() -> None:
    assert not ts.is_tailscale_ip("127.0.0.1")
    assert not ts.is_tailscale_ip("0.0.0.0")
    assert not ts.is_tailscale_ip("192.168.1.1")
    assert not ts.is_tailscale_ip("10.0.0.5")
    assert not ts.is_tailscale_ip("8.8.8.8")
    # 100.0.0.0/8 outside the 100.64.0.0/10 CGNAT range
    assert not ts.is_tailscale_ip("100.63.255.255")
    assert not ts.is_tailscale_ip("100.128.0.0")
    assert not ts.is_tailscale_ip("not-an-ip")
    assert not ts.is_tailscale_ip("")


def test_detect_tailscale_ip_returns_none_when_binary_missing() -> None:
    empty = type("O", (), {"returncode": 0, "stdout": ""})()
    with patch("alpi.host.tailscale.shutil.which", return_value=None), \
         patch("alpi.host.tailscale.os.access", return_value=False), \
         patch("alpi.host.tailscale.subprocess.run", return_value=empty):
        assert ts.detect_tailscale_ip() is None


def test_detect_tailscale_ip_parses_cli_output() -> None:
    class FakeOut:
        returncode = 0
        stdout = "100.86.43.12\nfd7a:115c:a1e0::1\n"

    with patch("alpi.host.tailscale.shutil.which", return_value="/usr/bin/tailscale"), \
         patch("alpi.host.tailscale.subprocess.run", return_value=FakeOut()):
        assert ts.detect_tailscale_ip() == "100.86.43.12"


def test_detect_tailscale_ip_falls_back_to_app_bundle() -> None:
    """macOS App Store / DMG installs leave $PATH untouched; the .app
    bundle binary must still be picked up."""
    class FakeOut:
        returncode = 0
        stdout = "100.114.140.25\n"

    captured: dict[str, list[str]] = {}

    def fake_run(cmd, **_kwargs):
        captured["cmd"] = cmd
        return FakeOut()

    def fake_access(path: str, _mode: int) -> bool:
        return path == "/Applications/Tailscale.app/Contents/MacOS/Tailscale"

    with patch("alpi.host.tailscale.shutil.which", return_value=None), \
         patch("alpi.host.tailscale.os.access", side_effect=fake_access), \
         patch("alpi.host.tailscale.subprocess.run", side_effect=fake_run):
        assert ts.detect_tailscale_ip() == "100.114.140.25"
    assert captured["cmd"][0] == "/Applications/Tailscale.app/Contents/MacOS/Tailscale"


def test_detect_tailscale_ip_returns_none_when_cli_fails() -> None:
    class FakeOut:
        returncode = 1
        stdout = ""

    with patch("alpi.host.tailscale.shutil.which", return_value="/usr/bin/tailscale"), \
         patch("alpi.host.tailscale.subprocess.run", return_value=FakeOut()):
        assert ts.detect_tailscale_ip() is None


def test_detect_tailscale_ip_falls_back_to_ifconfig_when_cli_unusable() -> None:
    """Under launchd on macOS the App Store Tailscale binary refuses to
    dispatch subcommands without a GUI/keychain context — exit 0, empty
    stdout. Parsing ``ifconfig`` keeps detection working."""
    cli_out = type("O", (), {"returncode": 0, "stdout": ""})()
    ifconfig_out = type("O", (), {
        "returncode": 0,
        "stdout": (
            "lo0: flags=8049<UP,LOOPBACK> mtu 16384\n"
            "\tinet 127.0.0.1 netmask 0xff000000\n"
            "utun4: flags=8051<UP,POINTOPOINT,RUNNING> mtu 1280\n"
            "\tinet 100.114.140.25 --> 100.114.140.25 netmask 0xffffffff\n"
        ),
    })()

    def fake_run(cmd, **_kwargs):
        if cmd[0].endswith("ifconfig"):
            return ifconfig_out
        return cli_out

    def fake_which(name: str) -> str | None:
        return {"tailscale": "/usr/bin/tailscale", "ifconfig": "/sbin/ifconfig"}.get(name)

    with patch("alpi.host.tailscale.shutil.which", side_effect=fake_which), \
         patch("alpi.host.tailscale.subprocess.run", side_effect=fake_run):
        assert ts.detect_tailscale_ip() == "100.114.140.25"


@pytest.mark.parametrize("addr", ["127.0.0.1", "::", ""])
def test_server_refuses_unsafe_bind(tmp_path: Path, addr: str) -> None:
    """Loopback, IPv6 unspecified, empty — all rejected."""
    home = tmp_path / "h"
    home.mkdir()
    with pytest.raises(ValueError, match="private network"):
        host_server.Server(home=home, tcp_bind=(addr, 49200))


def test_server_accepts_unspecified_bind(tmp_path: Path) -> None:
    """0.0.0.0 is resolve_bind_host's safe default (docker, hostname/custom):
    all interfaces, accepted everywhere — not docker-gated."""
    home = tmp_path / "h"
    home.mkdir()
    srv = host_server.Server(home=home, tcp_bind=("0.0.0.0", 49200))
    assert srv._tcp_bind == ("0.0.0.0", 49200)


@pytest.mark.parametrize(
    "addr",
    ["100.64.0.1", "100.114.140.25", "192.168.1.10", "10.0.0.5", "172.16.5.5"],
)
def test_server_accepts_tailscale_or_lan_bind(tmp_path: Path, addr: str) -> None:
    """Tailscale CGNAT and private RFC1918 ranges are allowed."""
    home = tmp_path / "h"
    home.mkdir()
    srv = host_server.Server(home=home, tcp_bind=(addr, 49200))
    assert srv._tcp_bind == (addr, 49200)


@pytest.mark.parametrize("addr", ["home-server.internal", "nas.tailnet.ts.net", "my-vpn-box"])
def test_server_accepts_custom_hostname_bind(tmp_path: Path, addr: str) -> None:
    """A private hostname / VPN / MagicDNS name is the operator's explicit choice."""
    home = tmp_path / "h"
    home.mkdir()
    srv = host_server.Server(home=home, tcp_bind=(addr, 49200))
    assert srv._tcp_bind == (addr, 49200)


def test_server_refuses_public_ip_without_optin(tmp_path: Path) -> None:
    home = tmp_path / "h"
    home.mkdir()
    with pytest.raises(ValueError, match="public IP|allow_public_bind"):
        host_server.Server(home=home, tcp_bind=("203.0.113.5", 49200))


def test_server_accepts_public_ip_with_optin(tmp_path: Path) -> None:
    home = tmp_path / "h"
    home.mkdir()
    srv = host_server.Server(
        home=home, tcp_bind=("203.0.113.5", 49200), allow_public_bind=True,
    )
    assert srv._tcp_bind == ("203.0.113.5", 49200)


def test_server_refuses_invalid_port(tmp_path: Path) -> None:
    home = tmp_path / "h"
    home.mkdir()
    with pytest.raises(ValueError, match="port"):
        host_server.Server(home=home, tcp_bind=("100.64.0.1", 0))
    with pytest.raises(ValueError, match="port"):
        host_server.Server(home=home, tcp_bind=("100.64.0.1", 70000))


def test_server_without_tcp_bind_only_serves_unix_socket(tmp_path: Path) -> None:
    home = tmp_path / "h"
    home.mkdir()
    srv = host_server.Server(home=home)
    assert srv._tcp_bind is None


@pytest.mark.asyncio
async def test_start_binds_unix_socket_without_tcp(short_tmp: Path) -> None:
    # host.sock comes up on start() with no TCP/network resolution — the slow Tailscale detect is deferred to enable_tcp().
    home = short_tmp / "h"
    home.mkdir()
    srv = host_server.Server(home=home, tcp_bind=None)
    await srv.start()
    try:
        assert srv.socket_path().exists()
        assert srv._ws_server is None
    finally:
        await srv.stop()
    assert not srv.socket_path().exists()


@pytest.mark.asyncio
async def test_enable_tcp_refuses_public_bind_without_optin(short_tmp: Path) -> None:
    home = short_tmp / "h"
    home.mkdir()
    srv = host_server.Server(home=home, tcp_bind=None)
    await srv.start()
    try:
        with pytest.raises(ValueError):
            await srv.enable_tcp(("8.8.8.8", 49200))
        assert srv._ws_server is None
    finally:
        await srv.stop()


@pytest.mark.asyncio
async def test_server_accepts_calls_over_websocket_when_bound(
    short_tmp: Path, monkeypatch,
) -> None:
    """End-to-end: bind to 127.0.0.1 (after monkeypatching the validator
    to allow it) and confirm the same dispatcher answers JSON-RPC over
    WebSocket. The validator is the real safety boundary; this test
    exercises only the WS plumbing."""
    home = short_tmp / "h"
    home.mkdir()
    # Devices store reads from home_mod._ROOT — pin it inside short_tmp
    # so we don't pick up any real ~/.alpi/host/devices.yaml.
    from alpi import home as home_mod
    monkeypatch.setattr(home_mod, "_ROOT", short_tmp)

    from alpi.host import devices as devices_mod
    row = devices_mod.add(label="test", role="member")

    with patch.object(
        host_server.Server, "_validate_tcp_bind",
        staticmethod(lambda b, allow_public_bind=False: b),
    ):
        srv = host_server.Server(home=home, tcp_bind=("127.0.0.1", 0))

        async def handler(_params, _server):
            return {"pong": True}

        srv.register("host.ping", handler)
        await srv.start()
        try:
            assert srv._ws_server is not None
            sockets = srv._ws_server.sockets
            assert sockets
            port = sockets[0].getsockname()[1]
            async with websockets.connect(f"ws://127.0.0.1:{port}") as ws:
                await ws.send(json.dumps({
                    "id": "1", "method": "host.ping",
                    "params": {"auth_token": row["token"]},
                }))
                response = json.loads(await ws.recv())
            assert response["result"] == {"pong": True}
        finally:
            await srv.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize("abort", [False, True])
async def test_only_a_connection_that_says_nothing_leaves_no_log_line(short_tmp: Path, monkeypatch, caplog, abort) -> None:
    home = short_tmp / "h"
    home.mkdir()
    from alpi import home as home_mod
    monkeypatch.setattr(home_mod, "_ROOT", short_tmp)
    made, lost = [], []

    class Watched(host_server._Connection):
        def connection_made(self, transport) -> None:
            super().connection_made(transport)
            made.append(self)

        def connection_lost(self, exc) -> None:
            super().connection_lost(exc)
            lost.append(self)

    monkeypatch.setattr(host_server, "_Connection", Watched)
    with patch.object(host_server.Server, "_validate_tcp_bind", staticmethod(lambda bind, allow_public=False: bind)):
        srv = host_server.Server(home=home, tcp_bind=("127.0.0.1", 0))
        monkeypatch.setattr(srv, "_handle_websocket", AsyncMock(side_effect=RuntimeError("boom")))
        await srv.start()
        try:
            port = srv._ws_server.sockets[0].getsockname()[1]

            def errors() -> list[str]:
                return [r.getMessage() for r in caplog.records if r.name == "websockets.server" and r.levelname == "ERROR"]

            _, writer = await asyncio.open_connection("127.0.0.1", port)
            async with asyncio.timeout(5):
                while not made:
                    await asyncio.sleep(0.01)
                writer.transport.abort() if abort else writer.close()
                while not lost:
                    await asyncio.sleep(0.01)
            await asyncio.sleep(0.1)
            assert errors() == []

            async with asyncio.timeout(5):
                async with websockets.connect(f"ws://127.0.0.1:{port}") as ws:
                    with pytest.raises(websockets.ConnectionClosed):
                        await ws.recv()
                while not errors():
                    await asyncio.sleep(0.01)
            assert errors() == ["connection handler failed"]
        finally:
            await srv.stop()


@pytest.mark.asyncio
async def test_enable_tcp_after_start_serves_websocket(short_tmp: Path, monkeypatch) -> None:
    # start() unix-only, then enable_tcp() dynamically binds a working WS listener.
    home = short_tmp / "h"
    home.mkdir()
    from alpi import home as home_mod
    monkeypatch.setattr(home_mod, "_ROOT", short_tmp)
    from alpi.host import devices as devices_mod
    row = devices_mod.add(label="test", role="member")

    with patch.object(
        host_server.Server, "_validate_tcp_bind",
        staticmethod(lambda b, allow_public_bind=False: b),
    ):
        srv = host_server.Server(home=home, tcp_bind=None)

        async def handler(_params, _server):
            return {"pong": True}

        srv.register("host.ping", handler)
        await srv.start()
        try:
            assert srv._ws_server is None
            await srv.enable_tcp(("127.0.0.1", 0))
            assert srv._ws_server is not None
            sockets = srv._ws_server.sockets
            assert sockets
            port = sockets[0].getsockname()[1]
            async with websockets.connect(f"ws://127.0.0.1:{port}") as ws:
                await ws.send(json.dumps({
                    "id": "1", "method": "host.ping",
                    "params": {"auth_token": row["token"]},
                }))
                response = json.loads(await ws.recv())
            assert response["result"] == {"pong": True}
        finally:
            await srv.stop()


@pytest.mark.asyncio
async def test_run_host_keeps_unix_when_tcp_bind_fails(short_tmp: Path, monkeypatch) -> None:
    import asyncio
    from alpi import service
    from alpi import home as home_mod

    monkeypatch.setattr(home_mod, "_ROOT", short_tmp)
    monkeypatch.setattr("alpi.host.network.resolve_host_tcp_bind", lambda h: ("100.64.0.1", 49200))

    async def _boom(self, host, port):  # the WS listener fails to bind...
        raise OSError("address already in use")
    monkeypatch.setattr(host_server.Server, "_start_ws", _boom)

    task = asyncio.create_task(service._run_host(short_tmp, "default"))
    sock = short_tmp / "host" / "host.sock"
    try:
        for _ in range(150):
            if sock.exists():
                break
            await asyncio.sleep(0.02)
        assert sock.exists()  # ...but host.sock stays up and serving
        reader, writer = await asyncio.open_unix_connection(str(sock))
        writer.write(b'{"id":"r","method":"host.version"}\n')
        await writer.drain()
        line = await asyncio.wait_for(reader.readline(), timeout=2.0)
        assert b'"result"' in line
        writer.close()
        await writer.wait_closed()
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    assert not sock.exists()  # stop() cleaned up on cancel


@pytest.mark.asyncio
async def test_server_accepts_multiple_calls_on_one_websocket(
    short_tmp: Path, monkeypatch,
) -> None:
    home = short_tmp / "h"
    home.mkdir()
    from alpi import home as home_mod
    monkeypatch.setattr(home_mod, "_ROOT", short_tmp)

    from alpi.host import devices as devices_mod
    row = devices_mod.add(label="test", role="member")

    with patch.object(
        host_server.Server, "_validate_tcp_bind",
        staticmethod(lambda b, allow_public_bind=False: b),
    ):
        srv = host_server.Server(home=home, tcp_bind=("127.0.0.1", 0))

        async def handler(params, _server):
            return {"pong": params["n"]}

        srv.register("host.ping", handler)
        await srv.start()
        try:
            assert srv._ws_server is not None
            port = srv._ws_server.sockets[0].getsockname()[1]
            async with websockets.connect(f"ws://127.0.0.1:{port}") as ws:
                await ws.send(json.dumps({
                    "id": "1", "method": "host.ping",
                    "params": {"auth_token": row["token"], "n": 1},
                }))
                first = json.loads(await ws.recv())
                await ws.send(json.dumps({
                    "id": "2", "method": "host.ping",
                    "params": {"auth_token": row["token"], "n": 2},
                }))
                second = json.loads(await ws.recv())
            assert first["result"] == {"pong": 1}
            assert second["result"] == {"pong": 2}
        finally:
            await srv.stop()


@pytest.mark.asyncio
async def test_ws_rejects_request_without_token_once_paired(
    short_tmp: Path, monkeypatch,
) -> None:
    """Once a device exists, missing/invalid tokens must hit auth-failed."""
    home = short_tmp / "h"
    home.mkdir()
    from alpi import home as home_mod
    monkeypatch.setattr(home_mod, "_ROOT", short_tmp)
    from alpi.host import devices
    devices.add(label="ipad")  # store no longer empty → enforcement on

    with patch.object(host_server.Server, "_validate_tcp_bind",
                      staticmethod(lambda b, allow_public_bind=False: b)):
        srv = host_server.Server(home=home, tcp_bind=("127.0.0.1", 0))

        async def handler(_p, _s):
            return {"pong": True}

        srv.register("host.ping", handler)
        await srv.start()
        try:
            port = srv._ws_server.sockets[0].getsockname()[1]
            async with websockets.connect(f"ws://127.0.0.1:{port}") as ws:
                await ws.send(json.dumps({
                    "id": "1", "method": "host.ping", "params": {},
                }))
                response = json.loads(await ws.recv())
            assert response["error"]["code"] == -32000
            assert response["error"]["message"] == "auth-failed"
        finally:
            await srv.stop()


@pytest.mark.asyncio
async def test_ws_accepts_request_with_valid_token(
    short_tmp: Path, monkeypatch,
) -> None:
    home = short_tmp / "h"
    home.mkdir()
    from alpi import home as home_mod
    monkeypatch.setattr(home_mod, "_ROOT", short_tmp)
    from alpi.host import devices
    row = devices.add(label="iphone")

    with patch.object(host_server.Server, "_validate_tcp_bind",
                      staticmethod(lambda b, allow_public_bind=False: b)):
        srv = host_server.Server(home=home, tcp_bind=("127.0.0.1", 0))

        async def handler(_p, _s):
            return {"pong": True}

        srv.register("host.ping", handler)
        await srv.start()
        try:
            port = srv._ws_server.sockets[0].getsockname()[1]
            async with websockets.connect(f"ws://127.0.0.1:{port}") as ws:
                await ws.send(json.dumps({
                    "id": "1",
                    "method": "host.ping",
                    "params": {"auth_token": row["token"]},
                }))
                response = json.loads(await ws.recv())
            assert response["result"] == {"pong": True}
        finally:
            await srv.stop()


@pytest.mark.asyncio
async def test_ws_accepts_attachment_sized_messages(
    short_tmp: Path, monkeypatch,
) -> None:
    # 5 MiB message > the websockets library's 1 MiB default max_size — must be answered, not closed with 1009.
    home = short_tmp / "h"
    home.mkdir()
    from alpi import home as home_mod
    monkeypatch.setattr(home_mod, "_ROOT", short_tmp)
    from alpi.host import devices
    row = devices.add(label="test", role="member")

    with patch.object(host_server.Server, "_validate_tcp_bind",
                      staticmethod(lambda b, allow_public_bind=False: b)):
        srv = host_server.Server(home=home, tcp_bind=("127.0.0.1", 0))

        async def handler(params, _s):
            return {"echo_len": len(params.get("blob") or "")}

        srv.register("host.ping", handler)
        await srv.start()
        try:
            port = srv._ws_server.sockets[0].getsockname()[1]
            blob = "A" * (5 * 1024 * 1024)
            async with websockets.connect(
                f"ws://127.0.0.1:{port}", max_size=None,
            ) as ws:
                await ws.send(json.dumps({
                    "id": "1",
                    "method": "host.ping",
                    "params": {"auth_token": row["token"], "blob": blob},
                }))
                response = json.loads(await ws.recv())
            assert response["result"] == {"echo_len": len(blob)}
        finally:
            await srv.stop()


@pytest.mark.asyncio
async def test_ws_stages_multi_mib_attachment_and_rejects_over_cap(
    short_tmp: Path, monkeypatch,
) -> None:
    import base64 as b64mod
    from alpi.host import attachments_rpc

    home = short_tmp / "h"
    home.mkdir()
    from alpi import home as home_mod
    monkeypatch.setattr(home_mod, "_ROOT", short_tmp)
    from alpi.host import devices
    row = devices.add(label="test", role="member")

    with patch.object(host_server.Server, "_validate_tcp_bind",
                      staticmethod(lambda b, allow_public_bind=False: b)):
        srv = host_server.Server(home=home, tcp_bind=("127.0.0.1", 0))
        attachments_rpc.register(srv)
        await srv.start()
        try:
            port = srv._ws_server.sockets[0].getsockname()[1]
            png = b"\x89PNG\r\n\x1a\n" + b"\x00" * (2 * 1024 * 1024)
            over_text = "x" * (3 * 1024 * 1024)
            async with websockets.connect(
                f"ws://127.0.0.1:{port}", max_size=None,
            ) as ws:
                await ws.send(json.dumps({
                    "id": "1", "method": "host.attachments.stage",
                    "params": {
                        "auth_token": row["token"], "profile": "default",
                        "name": "big.png", "mime": "image/png",
                        "data_base64": b64mod.b64encode(png).decode(),
                    },
                }))
                staged = json.loads(await ws.recv())
                assert staged["result"]["ok"] is True
                assert staged["result"]["attachment"]["size"] == len(png)

                await ws.send(json.dumps({
                    "id": "2", "method": "host.attachments.stage",
                    "params": {
                        "auth_token": row["token"], "profile": "default",
                        "name": "big.txt", "mime": "text/plain",
                        "data_base64": b64mod.b64encode(over_text.encode()).decode(),
                    },
                }))
                rejected = json.loads(await ws.recv())
                assert rejected["error"]["code"] == -32602
                assert "cap" in rejected["error"]["message"]

                await ws.send(json.dumps({
                    "id": "3", "method": "host.attachments.stage",
                    "params": {
                        "auth_token": row["token"], "profile": "default",
                        "name": "ok.png", "mime": "image/png",
                        "data_base64": b64mod.b64encode(b"\x89PNG\r\n\x1a\nok").decode(),
                    },
                }))
                after = json.loads(await ws.recv())
                assert after["result"]["ok"] is True
        finally:
            await srv.stop()


@pytest.mark.asyncio
async def test_unix_socket_accepts_large_messages(short_tmp: Path) -> None:
    # >64 KiB line exceeds asyncio's default StreamReader limit — must be answered, not dropped.
    import asyncio
    home = short_tmp / "h"
    home.mkdir()
    srv = host_server.Server(home=home)

    async def handler(params, _s):
        return {"echo_len": len(params.get("blob") or "")}

    srv.register("host.ping", handler)
    await srv.start()
    try:
        reader, writer = await asyncio.open_unix_connection(
            path=str(srv.socket_path()), limit=host_server._max_message_bytes(),
        )
        blob = "A" * (256 * 1024)
        writer.write((json.dumps({
            "id": "1", "method": "host.ping", "params": {"blob": blob},
        }) + "\n").encode())
        await writer.drain()
        response = json.loads(await reader.readline())
        writer.close()
        await writer.wait_closed()
        assert response["result"] == {"echo_len": len(blob)}
    finally:
        await srv.stop()


def test_max_message_bytes_covers_the_attachment_cap() -> None:
    from alpi.attachments import MAX_FILE_BYTES
    import base64
    encoded = len(base64.b64encode(b"x" * MAX_FILE_BYTES))
    assert host_server._max_message_bytes() > encoded


def test_websocket_limits_read_daemon_environment(short_tmp: Path, monkeypatch) -> None:
    monkeypatch.setenv("ALPI_HOST_WS_AUTH_TIMEOUT", "12.5")
    monkeypatch.setenv("ALPI_HOST_WS_AUTH_RECHECK", "2.5")
    monkeypatch.setenv("ALPI_HOST_WS_CLOSE_TIMEOUT", "0.5")
    monkeypatch.setenv("ALPI_HOST_WS_REVOCATION_RETRY", "7.5")
    monkeypatch.setenv("ALPI_HOST_WS_MAX_CONNECTIONS", "64")
    monkeypatch.setenv("ALPI_HOST_WS_MAX_CONNECTIONS_PER_DEVICE", "6")
    monkeypatch.setenv("ALPI_HOST_WS_MAX_RPCS_PER_DEVICE", "5")

    server = host_server.Server(home=short_tmp)
    status = server.websocket_status()

    assert status["auth_timeout_seconds"] == 12.5
    assert status["auth_recheck_seconds"] == 2.5
    assert status["close_timeout_seconds"] == 0.5
    assert status["revocation_retry_seconds"] == 7.5
    assert status["connection_limit"] == 64
    assert status["connections_per_device_limit"] == 6
    assert status["rpcs_per_device_limit"] == 5


async def _start_security_test_server(short_tmp: Path, monkeypatch):
    from alpi import home as home_mod

    home = short_tmp / "h"
    home.mkdir(exist_ok=True)
    monkeypatch.setattr(home_mod, "_ROOT", short_tmp)
    with patch.object(
        host_server.Server, "_validate_tcp_bind",
        staticmethod(lambda bind, allow_public_bind=False: bind),
    ):
        server = host_server.Server(home=home, tcp_bind=("127.0.0.1", 0))

    async def ping(params, _server):
        return {"pong": params.get("value", True)}

    server.register("host.ping", ping)
    await server.start()
    port = server._ws_server.sockets[0].getsockname()[1]
    return server, f"ws://127.0.0.1:{port}"


def _ws_request(token: str, request_id: str = "1", **params) -> str:
    return json.dumps({
        "id": request_id,
        "method": "host.ping",
        "params": {"auth_token": token, **params},
    })


@pytest.mark.asyncio
async def test_websocket_exchanges_pairing_before_authentication(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    connections.register(server)
    row, pairing = connections.create_pairing_connection("Phone")
    try:
        async with websockets.connect(url) as ws:
            await ws.send(json.dumps({
                "id": "pair",
                "method": "host.connections.exchange_pairing",
                "params": {
                    "pairing_token": pairing["token"],
                    "client": "desktop",
                    "name": "MacBook",
                    "app_version": "1.0",
                },
            }))
            result = json.loads(await ws.recv())["result"]
            assert result["connection_id"] == row["id"]
            assert result["device_id"]
            assert connections.authenticate(result["token"]).valid
            with pytest.raises(websockets.ConnectionClosedOK):
                await ws.recv()

        async with websockets.connect(url) as replay:
            await replay.send(json.dumps({
                "id": "replay",
                "method": "host.connections.exchange_pairing",
                "params": {"pairing_token": pairing["token"]},
            }))
            error = json.loads(await replay.recv())["error"]
            assert error["code"] == -32011
            assert error["message"] == "pairing-used"
        assert server.websocket_status()["pairing_exchange_attempts"] == 2
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_authenticated_socket_cannot_call_pairing_exchange(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    connections.register(server)
    _connection, device = connections.create_connection("Member")
    _pending_connection, pairing = connections.create_pairing_connection("Phone")
    try:
        async with websockets.connect(url) as ws:
            await ws.send(_ws_request(device["token"], "auth"))
            assert json.loads(await ws.recv())["result"]["pong"] is True
            await ws.send(json.dumps({
                "id": "pair",
                "method": "host.connections.exchange_pairing",
                "params": {
                    "auth_token": device["token"],
                    "pairing_token": pairing["token"],
                },
            }))
            error = json.loads(await ws.recv())["error"]
            assert error["code"] == -32001
            assert error["message"] == "forbidden"
        assert connections.pairing_status(
            _pending_connection["id"], pairing["id"],
        )["status"] == "pending"
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_preauth_pairing_hides_unexpected_exception_details(
    short_tmp: Path, monkeypatch,
) -> None:
    server, url = await _start_security_test_server(short_tmp, monkeypatch)

    async def crash(_params, _server):
        raise RuntimeError("sensitive filesystem detail")

    server.register("host.connections.exchange_pairing", crash)
    try:
        async with websockets.connect(url) as ws:
            await ws.send(json.dumps({
                "id": "pair",
                "method": "host.connections.exchange_pairing",
                "params": {"pairing_token": "invalid"},
            }))
            error = json.loads(await ws.recv())["error"]
            assert error == {"code": -32603, "message": "internal-error"}
        assert server.websocket_status()["pairing_exchange_attempts"] == 1
    finally:
        await server.stop()


@pytest.mark.parametrize("method,params", [
    ("host.connections.list", {}),
    ("host.connections.create", {"label": "Unauthorized"}),
    ("host.connections.pairing_status", {
        "connection_id": "conn_unknown", "pairing_id": "pair_unknown",
    }),
    ("host.connections.cancel_pairing", {
        "connection_id": "conn_unknown", "pairing_id": "pair_unknown",
    }),
])
@pytest.mark.asyncio
async def test_first_frame_allows_only_pairing_exchange_without_authentication(
    short_tmp: Path, monkeypatch, method: str, params: dict,
) -> None:
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    connections.register(server)
    try:
        async with websockets.connect(url) as ws:
            await ws.send(json.dumps({"id": "unauth", "method": method, "params": params}))
            error = json.loads(await ws.recv())["error"]
            assert error == {"code": -32000, "message": "auth-failed"}
            with pytest.raises(websockets.ConnectionClosedError):
                await ws.recv()
            assert ws.close_code == 1008
        assert connections.list_connections() == []
    finally:
        await server.stop()


def test_ws_source_key_trusts_forwarded_for_only_from_configured_proxies() -> None:
    import ipaddress

    key = host_server._ws_source_key
    proxy = (ipaddress.ip_network("127.0.0.1/32"),)
    chain = (ipaddress.ip_network("127.0.0.1/32"), ipaddress.ip_network("10.0.0.2/32"))

    assert key("127.0.0.1", "203.0.113.5") == "127.0.0.1"
    assert key("172.17.0.1", "203.0.113.5") == "172.17.0.1"
    assert key("100.64.0.9", "203.0.113.5") == "100.64.0.9"
    assert key("127.0.0.1", "203.0.113.5, 10.0.0.2", proxy) == "10.0.0.2"
    assert key("127.0.0.1", "203.0.113.5, 10.0.0.2", chain) == "203.0.113.5"
    assert key("127.0.0.1", " 198.51.100.7 ", proxy) == "198.51.100.7"
    assert key("127.0.0.1", "not-an-ip", proxy) == "127.0.0.1"
    assert key("127.0.0.1", "203.0.113.5, garbage", proxy) == "127.0.0.1"
    assert key("127.0.0.1", "127.0.0.1", proxy) == "127.0.0.1"
    assert key("8.8.8.8", "203.0.113.5", proxy) == "8.8.8.8"
    assert key(None, None, proxy) == "unknown"
    assert key("2a01:4f8:1:2::5", None) == key("2a01:4f8:1:2:ffff::9", None) == "2a01:4f8:1:2::/64"
    assert key("2a01:4f8:1:3::5", None) != key("2a01:4f8:1:2::5", None)
    assert key("fd7a:115c:a1e0::4301:1", None) != key("fd7a:115c:a1e0::9999:2", None)
    assert key("fe80::1", None) == "fe80::1"
    assert key("::ffff:203.0.113.5", None) == "203.0.113.5"
    assert host_server._parse_networks("127.0.0.1, 10.0.0.0/8 ,bogus") == (
        ipaddress.ip_network("127.0.0.1/32"), ipaddress.ip_network("10.0.0.0/8"),
    )


async def _fail_auth_once(url: str, **connect_kwargs) -> None:
    async with websockets.connect(url, **connect_kwargs) as ws:
        await ws.send(_ws_request("invalid-token"))
        assert json.loads(await ws.recv())["error"]["message"] == "auth-failed"
        with pytest.raises(websockets.ConnectionClosedError):
            await ws.recv()
        assert ws.close_code == 1008


@pytest.mark.asyncio
async def test_websocket_throttles_authentication_failures_per_source(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.alp.rate_limit import RateLimiter
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    server._ws_auth_failures = RateLimiter(default_per_minute=2)
    _, device = connections.create_connection("Javi")
    try:
        await _fail_auth_once(url)
        await _fail_auth_once(url)

        async with websockets.connect(url) as ws:
            with pytest.raises(websockets.ConnectionClosedError):
                await ws.send(_ws_request(device["token"]))
                await ws.recv()
            assert ws.close_code == 1013
            assert ws.close_reason == "auth-rate-limited"
        assert server.websocket_status()["auth_rate_limited"] == 1
        assert server.websocket_status()["auth_failures"] == 2
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_websocket_ignores_forwarded_for_from_a_direct_client(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.alp.rate_limit import RateLimiter

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    server._ws_auth_failures = RateLimiter(default_per_minute=2)
    try:
        await _fail_auth_once(url, additional_headers={"X-Forwarded-For": "203.0.113.1"})
        await _fail_auth_once(url, additional_headers={"X-Forwarded-For": "203.0.113.2"})

        async with websockets.connect(url, additional_headers={"X-Forwarded-For": "203.0.113.3"}) as ws:
            with pytest.raises(websockets.ConnectionClosedError):
                await ws.send(_ws_request("invalid-token"))
                await ws.recv()
            assert ws.close_code == 1013
            assert ws.close_reason == "auth-rate-limited"
        assert server.websocket_status()["auth_rate_limited"] == 1
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_websocket_keys_by_forwarded_client_behind_a_configured_proxy(
    short_tmp: Path, monkeypatch,
) -> None:
    import ipaddress

    from alpi.alp.rate_limit import RateLimiter
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    server._ws_auth_failures = RateLimiter(default_per_minute=1)
    server._ws_trusted_proxies = (ipaddress.ip_network("127.0.0.1/32"),)
    _, device = connections.create_connection("Javi")
    try:
        await _fail_auth_once(url, additional_headers={"X-Forwarded-For": "203.0.113.1"})

        async with websockets.connect(url, additional_headers={"X-Forwarded-For": "203.0.113.1"}) as ws:
            with pytest.raises(websockets.ConnectionClosedError):
                await ws.send(_ws_request(device["token"]))
                await ws.recv()
            assert ws.close_code == 1013
            assert ws.close_reason == "auth-rate-limited"

        async with websockets.connect(url, additional_headers={"X-Forwarded-For": "203.0.113.2"}) as ws:
            await ws.send(_ws_request(device["token"]))
            assert json.loads(await ws.recv())["result"] == {"pong": True}
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_websocket_internal_pairing_errors_do_not_count_toward_the_throttle(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.alp.rate_limit import RateLimiter
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    connections.register(server)
    server._ws_auth_failures = RateLimiter(default_per_minute=1)
    _, device = connections.create_connection("Javi")

    def explode(*_args, **_kwargs):
        raise RuntimeError("store hiccup")

    monkeypatch.setattr(connections, "exchange_pairing", explode)
    try:
        async with websockets.connect(url) as ws:
            await ws.send(json.dumps({
                "id": "pair", "method": "host.connections.exchange_pairing",
                "params": {"pairing_token": "whatever"},
            }))
            assert json.loads(await ws.recv())["error"]["code"] == -32603

        async with websockets.connect(url) as ws:
            await ws.send(_ws_request(device["token"]))
            assert json.loads(await ws.recv())["result"] == {"pong": True}
        assert server.websocket_status()["auth_rate_limited"] == 0
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_websocket_counts_failed_pairing_exchanges_toward_the_throttle(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.alp.rate_limit import RateLimiter
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    connections.register(server)
    server._ws_auth_failures = RateLimiter(default_per_minute=1)
    try:
        async with websockets.connect(url) as ws:
            await ws.send(json.dumps({
                "id": "pair", "method": "host.connections.exchange_pairing",
                "params": {"pairing_token": "not-a-grant"},
            }))
            assert json.loads(await ws.recv())["error"]["code"] == -32011

        async with websockets.connect(url) as ws:
            with pytest.raises(websockets.ConnectionClosedError):
                await ws.recv()
            assert ws.close_code == 1013
            assert ws.close_reason == "auth-rate-limited"
        assert server.websocket_status()["auth_rate_limited"] == 1
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_websocket_successful_authentication_never_counts_toward_the_throttle(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.alp.rate_limit import RateLimiter
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    server._ws_auth_failures = RateLimiter(default_per_minute=1)
    _, device = connections.create_connection("Javi")
    try:
        for index in range(3):
            async with websockets.connect(url) as ws:
                await ws.send(_ws_request(device["token"], str(index)))
                assert json.loads(await ws.recv())["result"] == {"pong": True}
        assert server.websocket_status()["auth_rate_limited"] == 0
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_websocket_requires_authentication_before_deadline(
    short_tmp: Path, monkeypatch,
) -> None:
    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    server._ws_auth_timeout = 0.05
    try:
        async with websockets.connect(url) as ws:
            with pytest.raises(websockets.ConnectionClosedError):
                await ws.recv()
            assert ws.close_code == 1008
        assert server.websocket_status()["auth_timeouts"] == 1
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_websocket_closes_after_invalid_authentication(
    short_tmp: Path, monkeypatch,
) -> None:
    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    try:
        async with websockets.connect(url) as ws:
            await ws.send(_ws_request("invalid-token"))
            response = json.loads(await ws.recv())
            assert response["error"]["message"] == "auth-failed"
            with pytest.raises(websockets.ConnectionClosedError):
                await ws.recv()
            assert ws.close_code == 1008
        assert server.websocket_status()["auth_failures"] == 1
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_plain_http_requests_do_not_block_websocket_handshakes(
    short_tmp: Path, monkeypatch,
) -> None:
    server, url = await _start_security_test_server(short_tmp, monkeypatch)

    class PlainRequest:
        class Headers:
            @staticmethod
            def get_all(_name):
                return []

        headers = Headers()

    try:
        for _ in range(260):
            assert server._process_ws_handshake(None, PlainRequest()) is None

        async with websockets.connect(url) as ws:
            assert server.websocket_status()["handshakes"] == 1
            await ws.close()
    finally:
        await server.stop()


def test_handshake_hook_handles_duplicate_and_malformed_upgrade_headers(short_tmp: Path) -> None:
    class Headers:
        def __init__(self, values=None, error: Exception | None = None):
            self.values = values or []
            self.error = error

        def get_all(self, _name):
            if self.error is not None:
                raise self.error
            return self.values

    class Connection:
        def respond(self, status, body):
            return status, body

    server = host_server.Server(home=short_tmp)
    duplicate = type("Request", (), {"headers": Headers(["websocket", "websocket"])})()
    malformed = type("Request", (), {"headers": Headers(error=ValueError("bad header"))})()

    assert server._process_ws_handshake(Connection(), duplicate) is None
    status, _body = server._process_ws_handshake(Connection(), malformed)
    assert status == 400
    assert server.websocket_status()["protocol_failures"] == 1


@pytest.mark.asyncio
async def test_websocket_limits_global_active_connections(
    short_tmp: Path, monkeypatch,
) -> None:
    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    server._ws_max_connections = 1
    try:
        first = await websockets.connect(url)
        try:
            with pytest.raises(websockets.InvalidStatus) as rejected:
                await websockets.connect(url)
            assert rejected.value.response.status_code == 503
        finally:
            await first.close()
        assert server.websocket_status()["handshakes_rejected"] == 1
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_websocket_limits_connections_per_device(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    _connection, device = connections.create_connection("Phone")
    server._ws_max_connections_per_device = 1
    try:
        async with websockets.connect(url) as first:
            await first.send(_ws_request(device["token"]))
            assert "result" in json.loads(await first.recv())
            async with websockets.connect(url) as second:
                await second.send(_ws_request(device["token"], "2"))
                rejected = json.loads(await second.recv())
                assert rejected["error"]["message"] == "too-many-connections"
                with pytest.raises(websockets.ConnectionClosedError):
                    await second.recv()
                assert second.close_code == 1013
                assert second.close_reason == "Device connection limit reached"
            await first.send(_ws_request(device["token"], "3"))
            assert "result" in json.loads(await first.recv())
        assert server.websocket_status()["device_connections_rejected"] == 1
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_websocket_cannot_change_device_identity(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    connection, first_device = connections.create_connection("Team")
    _connection, second_device = connections.add_device(connection["id"])
    try:
        async with websockets.connect(url) as ws:
            await ws.send(_ws_request(first_device["token"], "first"))
            assert "result" in json.loads(await ws.recv())

            await ws.send(_ws_request(second_device["token"], "second"))
            rejected = json.loads(await ws.recv())
            assert rejected["error"]["data"]["reason"] == "socket-identity-changed"
            with pytest.raises(websockets.ConnectionClosedError):
                await ws.recv()
            assert ws.close_code == 1008
        assert server.websocket_status()["auth_failures"] == 1
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_rpc_limit_is_per_device_and_keeps_other_device_working(
    short_tmp: Path, monkeypatch,
) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    connection, first_device = connections.create_connection("Team")
    _connection, second_device = connections.add_device(connection["id"])
    server._ws_max_rpcs_per_device = 1
    started = asyncio.Event()
    release = asyncio.Event()

    async def wait_stream(_params, _server, send):
        started.set()
        await release.wait()
        await send({"done": True})

    server.register_stream("host.wait", wait_stream)
    first_stream = await websockets.connect(url)
    same_device = await websockets.connect(url)
    other_device = await websockets.connect(url)
    try:
        await first_stream.send(json.dumps({
            "id": "stream", "method": "host.wait",
            "params": {"auth_token": first_device["token"]},
        }))
        await asyncio.wait_for(started.wait(), timeout=1)

        await same_device.send(_ws_request(first_device["token"], "same"))
        rejected = json.loads(await same_device.recv())
        assert rejected["error"]["message"] == "too-many-requests"

        await other_device.send(_ws_request(second_device["token"], "other"))
        assert json.loads(await other_device.recv())["result"]["pong"] is True
        assert server.websocket_status()["device_rpcs_rejected"] == 1

        release.set()
        assert json.loads(await first_stream.recv()) == {"id": "stream", "done": True}
        await asyncio.sleep(0)
        assert server._ws_rpc_counts == {}
    finally:
        release.set()
        await first_stream.close()
        await same_device.close()
        await other_device.close()
        await server.stop()


@pytest.mark.asyncio
async def test_revoking_one_device_closes_only_its_websockets(
    short_tmp: Path, monkeypatch,
) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    connection, revoked_device = connections.create_connection("Team")
    _connection, remaining_device = connections.add_device(connection["id"])
    server._ws_auth_recheck = 0.05
    stream_started = asyncio.Event()
    stream_cancelled = asyncio.Event()

    async def wait_stream(_params, _server, _send):
        stream_started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            stream_cancelled.set()
            raise

    server.register_stream("host.wait", wait_stream)
    revoked_ws = await websockets.connect(url)
    remaining_ws = await websockets.connect(url)
    try:
        await revoked_ws.send(json.dumps({
            "id": "revoked", "method": "host.wait",
            "params": {"auth_token": revoked_device["token"]},
        }))
        await remaining_ws.send(_ws_request(remaining_device["token"], "remaining"))
        await asyncio.wait_for(stream_started.wait(), timeout=1)
        assert "result" in json.loads(await remaining_ws.recv())

        assert connections.revoke_device(connection["id"], revoked_device["id"])
        with pytest.raises(websockets.ConnectionClosedError):
            await asyncio.wait_for(revoked_ws.recv(), timeout=1)
        assert revoked_ws.close_code == 1008
        await asyncio.wait_for(stream_cancelled.wait(), timeout=1)

        await remaining_ws.send(_ws_request(remaining_device["token"], "still-active"))
        assert "result" in json.loads(await remaining_ws.recv())
        assert server.websocket_status()["revoked_connections"] == 1
    finally:
        await revoked_ws.close()
        await remaining_ws.close()
        await server.stop()


@pytest.mark.parametrize("mutation", ["disable", "delete"])
@pytest.mark.asyncio
async def test_disabling_or_deleting_connection_closes_all_its_websockets(
    short_tmp: Path, monkeypatch, mutation: str,
) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    connection, first_device = connections.create_connection("Team")
    _connection, second_device = connections.add_device(connection["id"])
    server._ws_auth_recheck = 0.05
    first_ws = await websockets.connect(url)
    second_ws = await websockets.connect(url)
    try:
        await first_ws.send(_ws_request(first_device["token"], "first"))
        await second_ws.send(_ws_request(second_device["token"], "second"))
        assert "result" in json.loads(await first_ws.recv())
        assert "result" in json.loads(await second_ws.recv())

        if mutation == "disable":
            assert connections.update_connection(connection["id"], status="disabled")
        else:
            assert connections.delete_connection(connection["id"])

        for ws in (first_ws, second_ws):
            with pytest.raises(websockets.ConnectionClosedError):
                await asyncio.wait_for(ws.recv(), timeout=1)
            assert ws.close_code == 1008
        assert server.websocket_status()["revoked_connections"] == 2
    finally:
        await first_ws.close()
        await second_ws.close()
        await server.stop()


def _subscribe_request(token: str) -> str:
    return json.dumps({
        "id": "sub", "method": "host.events.subscribe",
        "params": {"auth_token": token, "kinds": ["approval.request"]},
    })


async def _subscribe(url: str, token: str):
    ws = await websockets.connect(url)
    await ws.send(_subscribe_request(token))
    assert json.loads(await ws.recv())["event"] == "subscribed"
    return ws


async def _next_event(ws, timeout: float):
    import asyncio

    try:
        return json.loads(await asyncio.wait_for(ws.recv(), timeout=timeout))
    except asyncio.TimeoutError:
        return None


async def _start_fast_recheck_server(short_tmp: Path, monkeypatch):
    monkeypatch.setenv("ALPI_HOST_WS_AUTH_RECHECK", "0.1")
    return await _start_security_test_server(short_tmp, monkeypatch)


@pytest.mark.asyncio
async def test_scope_change_closes_open_event_streams_and_reconnect_enforces_it(
    short_tmp: Path, monkeypatch,
) -> None:
    import asyncio
    from alpi.host import connections, events

    server, url = await _start_fast_recheck_server(short_tmp, monkeypatch)
    server.register_stream("host.events.subscribe", events._subscribe_handler)
    connection, device_a = connections.create_connection("Team")
    _connection, device_b = connections.add_device(connection["id"])
    ws = await _subscribe(url, device_b["token"])
    try:
        events.emit("approval.request", {
            "connection_id": connection["id"], "device_id": device_a["id"], "marker": "before",
        }, history=False)
        assert (await _next_event(ws, 2))["data"]["marker"] == "before"

        await connections._update({
            "connection_id": connection["id"], "session_scope": "device",
        }, server)

        with pytest.raises(websockets.ConnectionClosedError):
            await asyncio.wait_for(ws.recv(), timeout=2)
        assert ws.close_code == 1008
        assert ws.close_reason == "Authorization changed"

        ws = await _subscribe(url, device_b["token"])
        events.emit("approval.request", {
            "connection_id": connection["id"], "device_id": device_a["id"], "marker": "from-a",
        }, history=False)
        events.emit("approval.request", {
            "connection_id": connection["id"], "device_id": device_b["id"], "marker": "from-b",
        }, history=False)
        received = await _next_event(ws, 2)
        assert received["data"]["marker"] == "from-b"
        assert await _next_event(ws, 0.3) is None
    finally:
        await ws.close()
        await server.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize("update", [
    {"role": "admin"},
    {"profile_scope": ["ops"]},
    {"session_scope": "device"},
])
async def test_policy_change_closes_the_connections_websockets(
    short_tmp: Path, monkeypatch, update: dict,
) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_fast_recheck_server(short_tmp, monkeypatch)
    connection, device = connections.create_connection("Team")
    _other, other_device = connections.create_connection("Other")
    ws = await websockets.connect(url)
    other_ws = await websockets.connect(url)
    try:
        await ws.send(_ws_request(device["token"]))
        await other_ws.send(_ws_request(other_device["token"]))
        assert "result" in json.loads(await ws.recv())
        assert "result" in json.loads(await other_ws.recv())

        assert connections.update_connection(connection["id"], **update)

        with pytest.raises(websockets.ConnectionClosedError):
            await asyncio.wait_for(ws.recv(), timeout=2)
        assert ws.close_reason == "Authorization changed"
        await other_ws.send(_ws_request(other_device["token"], "again"))
        assert json.loads(await other_ws.recv())["id"] == "again"
    finally:
        await ws.close()
        await other_ws.close()
        await server.stop()


@pytest.mark.asyncio
async def test_update_that_keeps_the_policy_leaves_websockets_open(
    short_tmp: Path, monkeypatch,
) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_fast_recheck_server(short_tmp, monkeypatch)
    connection, device = connections.create_connection("Team")
    ws = await websockets.connect(url)
    try:
        await ws.send(_ws_request(device["token"]))
        assert "result" in json.loads(await ws.recv())

        await connections._update({
            "connection_id": connection["id"], "label": "Renamed",
            "role": "member", "session_scope": "connection", "profiles": [],
        }, server)
        await asyncio.sleep(0.3)

        await ws.send(_ws_request(device["token"], "still-open"))
        assert json.loads(await ws.recv())["id"] == "still-open"
    finally:
        await ws.close()
        await server.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize("setup", [
    {"role": "admin"},
    {"role": "admin", "session_scope": "device"},
    {"profile_scope": ["b", "a", "b"]},
    {"profile_scope": ["b", "a"], "session_scope": "device"},
])
async def test_unchanged_policy_never_closes_websockets(
    short_tmp: Path, monkeypatch, setup: dict,
) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_fast_recheck_server(short_tmp, monkeypatch)
    connection, device = connections.create_connection("Team")
    assert connections.update_connection(connection["id"], **setup)
    ws = await websockets.connect(url)
    try:
        await ws.send(_ws_request(device["token"], profile="a"))
        assert "result" in json.loads(await ws.recv())
        await asyncio.sleep(0.5)
        await ws.send(_ws_request(device["token"], "still-open", profile="a"))
        assert json.loads(await ws.recv())["id"] == "still-open"
    finally:
        await ws.close()
        await server.stop()


@pytest.mark.asyncio
async def test_policy_close_waits_for_the_callers_own_policy_request(
    short_tmp: Path, monkeypatch,
) -> None:
    import asyncio
    import time
    from alpi.host import admin_audit, connections

    real_record = admin_audit.record_request

    def slow_record(*args, **kwargs):
        time.sleep(0.4)
        return real_record(*args, **kwargs)

    monkeypatch.setattr(admin_audit, "record_request", slow_record)
    server, url = await _start_fast_recheck_server(short_tmp, monkeypatch)
    connections.register(server)
    connection, device = connections.create_connection("Admin", role="admin")
    ws = await websockets.connect(url)
    try:
        await ws.send(json.dumps({
            "id": "update", "method": "host.connections.update",
            "params": {
                "auth_token": device["token"], "connection_id": connection["id"],
                "session_scope": "device",
            },
        }))
        response = json.loads(await asyncio.wait_for(ws.recv(), timeout=3))
        assert response["result"] == {"ok": True}
        with pytest.raises(websockets.ConnectionClosedError):
            await asyncio.wait_for(ws.recv(), timeout=2)
        assert ws.close_reason == "Authorization changed"
    finally:
        await ws.close()
        await server.stop()


async def _open_device_sockets(url: str, token: str, count: int) -> list:
    sockets = []
    for index in range(count):
        ws = await websockets.connect(url)
        await ws.send(_ws_request(token, f"open-{index}"))
        assert "result" in json.loads(await ws.recv())
        sockets.append(ws)
    return sockets


async def _close_sockets_quietly(sockets: list) -> None:
    for ws in sockets:
        ws.transport.resume_reading()
        await ws.close()


async def _start_limited_server(short_tmp: Path, monkeypatch, limit: int):
    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    server._ws_max_connections_per_device = limit
    server._ws_probe_timeout = 1.0
    return server, url


@pytest.mark.asyncio
async def test_silent_sockets_do_not_block_a_device_at_its_limit(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.host import connections

    server, url = await _start_limited_server(short_tmp, monkeypatch, 3)
    _connection, device = connections.create_connection("Phone")
    silent = await _open_device_sockets(url, device["token"], 3)
    for ws in silent:
        ws.transport.pause_reading()
    fresh = await websockets.connect(url)
    try:
        await fresh.send(_ws_request(device["token"], "fresh"))
        response = json.loads(await fresh.recv())

        assert response["id"] == "fresh"
        assert "result" in response
        assert len(server._ws_by_device[(_connection["id"], device["id"])]) == 1
        assert server.websocket_status()["stale_connections_evicted"] == 3
    finally:
        await fresh.close()
        await _close_sockets_quietly(silent)
        await server.stop()


@pytest.mark.asyncio
async def test_responsive_sockets_keep_their_slots_at_the_limit(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.host import connections

    server, url = await _start_limited_server(short_tmp, monkeypatch, 3)
    connection, device = connections.create_connection("Phone")
    healthy = await _open_device_sockets(url, device["token"], 3)
    extra = await websockets.connect(url)
    try:
        await extra.send(_ws_request(device["token"], "extra"))
        response = json.loads(await extra.recv())

        assert response["error"]["code"] == -32029
        assert len(server._ws_by_device[(connection["id"], device["id"])]) == 3
        assert server.websocket_status()["stale_connections_evicted"] == 0
        for index, ws in enumerate(healthy):
            await ws.send(_ws_request(device["token"], f"alive-{index}"))
            assert json.loads(await ws.recv())["id"] == f"alive-{index}"
    finally:
        await extra.close()
        await _close_sockets_quietly(healthy)
        await server.stop()


@pytest.mark.asyncio
async def test_only_the_silent_socket_is_evicted_among_responsive_ones(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.host import connections

    server, url = await _start_limited_server(short_tmp, monkeypatch, 3)
    connection, device = connections.create_connection("Phone")
    sockets = await _open_device_sockets(url, device["token"], 3)
    sockets[0].transport.pause_reading()
    fresh = await websockets.connect(url)
    try:
        await fresh.send(_ws_request(device["token"], "fresh"))
        assert "result" in json.loads(await fresh.recv())

        assert len(server._ws_by_device[(connection["id"], device["id"])]) == 3
        assert server.websocket_status()["stale_connections_evicted"] == 1
        for ws in sockets[1:]:
            await ws.send(_ws_request(device["token"], "alive"))
            assert json.loads(await ws.recv())["id"] == "alive"
    finally:
        await fresh.close()
        await _close_sockets_quietly(sockets)
        await server.stop()


@pytest.mark.asyncio
async def test_a_socket_whose_ping_never_returns_is_evicted_within_the_probe_timeout(
    short_tmp: Path, monkeypatch,
) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_limited_server(short_tmp, monkeypatch, 2)
    server._ws_probe_timeout = 0.3
    connection, device = connections.create_connection("Phone")
    sockets = await _open_device_sockets(url, device["token"], 2)

    async def never_returns():
        await asyncio.Event().wait()

    for registered in server._ws_by_device[(connection["id"], device["id"])]:
        registered.ping = never_returns
    fresh = await websockets.connect(url)
    try:
        await fresh.send(_ws_request(device["token"], "fresh"))
        response = json.loads(await asyncio.wait_for(fresh.recv(), timeout=2))

        assert "result" in response
        assert server.websocket_status()["stale_connections_evicted"] == 2
        assert len(server._ws_by_device[(connection["id"], device["id"])]) == 1
    finally:
        await fresh.close()
        await _close_sockets_quietly(sockets)
        await server.stop()


@pytest.mark.asyncio
async def test_concurrent_admissions_count_each_eviction_once(
    short_tmp: Path, monkeypatch,
) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_limited_server(short_tmp, monkeypatch, 3)
    server._ws_probe_timeout = 0.3
    connection, device = connections.create_connection("Phone")
    silent = await _open_device_sockets(url, device["token"], 3)
    for ws in silent:
        ws.transport.pause_reading()
    fresh = [await websockets.connect(url) for _ in range(3)]
    try:
        for index, ws in enumerate(fresh):
            await ws.send(_ws_request(device["token"], f"fresh-{index}"))
        responses = [json.loads(await asyncio.wait_for(ws.recv(), timeout=3)) for ws in fresh]

        assert all("result" in response for response in responses)
        assert server.websocket_status()["stale_connections_evicted"] == 3
        assert len(server._ws_by_device[(connection["id"], device["id"])]) == 3
    finally:
        for ws in fresh:
            await ws.close()
        await _close_sockets_quietly(silent)
        await server.stop()


@pytest.mark.asyncio
async def test_a_pending_rpc_does_not_keep_other_sockets_on_the_old_policy(
    short_tmp: Path, monkeypatch,
) -> None:
    import asyncio
    from alpi.host import connections, events

    server, url = await _start_fast_recheck_server(short_tmp, monkeypatch)
    server.register_stream("host.events.subscribe", events._subscribe_handler)
    held = asyncio.Event()

    async def hold(_params, _server):
        await held.wait()
        return {}

    server.register("host.hold", hold)
    connection, _device_a = connections.create_connection("Team")
    _connection, device_b = connections.add_device(connection["id"])
    stream = await _subscribe(url, device_b["token"])
    busy = await websockets.connect(url)
    try:
        await busy.send(json.dumps({
            "id": "hold", "method": "host.hold", "params": {"auth_token": device_b["token"]},
        }))
        await asyncio.sleep(0.2)

        assert connections.update_connection(connection["id"], session_scope="device")

        with pytest.raises(websockets.ConnectionClosedError):
            await asyncio.wait_for(stream.recv(), timeout=1)
        assert stream.close_reason == "Authorization changed"
    finally:
        held.set()
        await stream.close()
        await busy.close()
        await server.stop()


@pytest.mark.asyncio
async def test_only_the_socket_editing_its_own_connection_waits_for_its_response(
    short_tmp: Path, monkeypatch,
) -> None:
    import asyncio
    import time
    from alpi.host import admin_audit, connections, events

    real_record = admin_audit.record_request

    def slow_record(*args, **kwargs):
        time.sleep(0.8)
        return real_record(*args, **kwargs)

    monkeypatch.setattr(admin_audit, "record_request", slow_record)
    server, url = await _start_fast_recheck_server(short_tmp, monkeypatch)
    server.register_stream("host.events.subscribe", events._subscribe_handler)
    connections.register(server)
    connection, device = connections.create_connection("Admin", role="admin")
    stream = await _subscribe(url, device["token"])
    editor = await websockets.connect(url)
    try:
        await editor.send(json.dumps({
            "id": "update", "method": "host.connections.update",
            "params": {
                "auth_token": device["token"], "connection_id": connection["id"],
                "session_scope": "device",
            },
        }))
        stream_closed = asyncio.ensure_future(stream.wait_closed())
        editor_answered = asyncio.ensure_future(editor.recv())
        done, _pending = await asyncio.wait(
            {stream_closed, editor_answered}, timeout=3, return_when=asyncio.FIRST_COMPLETED,
        )

        assert stream_closed in done
        assert editor_answered not in done
        assert json.loads(await asyncio.wait_for(editor_answered, timeout=3))["result"] == {"ok": True}
        with pytest.raises(websockets.ConnectionClosedError):
            await asyncio.wait_for(editor.recv(), timeout=2)
    finally:
        await editor.close()
        await server.stop()


@pytest.mark.asyncio
async def test_a_refused_policy_request_leaves_no_marker_behind(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.host import connections

    server, url = await _start_fast_recheck_server(short_tmp, monkeypatch)
    connections.register(server)
    connection, device = connections.create_connection("Member")
    ws = await websockets.connect(url)
    try:
        await ws.send(json.dumps({
            "id": "denied", "method": "host.connections.update",
            "params": {
                "auth_token": device["token"], "connection_id": connection["id"],
                "session_scope": "device",
            },
        }))
        response = json.loads(await ws.recv())

        assert response["error"]["code"] == -32001
        assert server._ws_policy_replies == {}
    finally:
        await ws.close()
        await server.stop()


@pytest.mark.asyncio
async def test_socket_registered_under_an_older_policy_is_closed(
    short_tmp: Path, monkeypatch,
) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_fast_recheck_server(short_tmp, monkeypatch)
    _connection, device = connections.create_connection("Team")
    ws = await websockets.connect(url)
    try:
        await ws.send(_ws_request(device["token"]))
        assert "result" in json.loads(await ws.recv())
        for registered in list(server._ws_policies):
            server._ws_policies[registered] = ("member", frozenset(), "device")

        with pytest.raises(websockets.ConnectionClosedError):
            await asyncio.wait_for(ws.recv(), timeout=2)
        assert ws.close_reason == "Authorization changed"
    finally:
        await ws.close()
        await server.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize("verb", ["promote", "demote", "set_profiles"])
async def test_legacy_role_and_profile_verbs_close_the_connections_websockets(
    short_tmp: Path, monkeypatch, verb: str,
) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_fast_recheck_server(short_tmp, monkeypatch)
    _connection, device = connections.create_connection(
        "Team", role="admin" if verb == "demote" else "member",
    )
    ws = await websockets.connect(url)
    try:
        await ws.send(_ws_request(device["token"]))
        assert "result" in json.loads(await ws.recv())

        params = {"token_id": device["token_id"]}
        if verb == "promote":
            await connections._legacy_promote(params, server)
        elif verb == "demote":
            await connections._legacy_demote(params, server)
        else:
            await connections._legacy_set_profiles({**params, "profiles": ["ops"]}, server)

        with pytest.raises(websockets.ConnectionClosedError):
            await asyncio.wait_for(ws.recv(), timeout=2)
        assert ws.close_reason == "Authorization changed"
    finally:
        await ws.close()
        await server.stop()


@pytest.mark.asyncio
async def test_admin_editing_its_own_connection_gets_the_response_before_the_close(
    short_tmp: Path, monkeypatch,
) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_fast_recheck_server(short_tmp, monkeypatch)
    connections.register(server)
    connection, device = connections.create_connection("Admin", role="admin")
    ws = await websockets.connect(url)
    try:
        await ws.send(json.dumps({
            "id": "update", "method": "host.connections.update",
            "params": {
                "auth_token": device["token"], "connection_id": connection["id"],
                "session_scope": "device",
            },
        }))
        response = json.loads(await asyncio.wait_for(ws.recv(), timeout=2))
        assert response["id"] == "update"
        assert response["result"] == {"ok": True}
        with pytest.raises(websockets.ConnectionClosedError):
            await asyncio.wait_for(ws.recv(), timeout=2)
        assert ws.close_reason == "Authorization changed"
    finally:
        await ws.close()
        await server.stop()


@pytest.mark.asyncio
async def test_authorization_store_failure_closes_authenticated_websockets(
    short_tmp: Path, monkeypatch,
) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    _connection, device = connections.create_connection("Phone")
    server._ws_auth_recheck = 0.05

    def fail_authorization_check():
        raise RuntimeError("store unavailable")

    monkeypatch.setattr(host_server, "_authorization_policies", fail_authorization_check)
    try:
        async with websockets.connect(url) as ws:
            await ws.send(_ws_request(device["token"]))
            assert "result" in json.loads(await ws.recv())
            with pytest.raises(websockets.ConnectionClosedError):
                await asyncio.wait_for(ws.recv(), timeout=1)
            assert ws.close_code == 1008
        assert server.websocket_status()["revoked_connections"] == 1
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_authentication_reads_external_revocation_without_cached_window(
    short_tmp: Path, monkeypatch,
) -> None:
    import yaml
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    server._ws_auth_recheck = 60
    _connection, device = connections.create_connection("Phone")
    assert connections.authenticate(device["token"]).valid

    path = connections.store_path()
    data = yaml.safe_load(path.read_text())
    data["connections"][0]["status"] = "disabled"
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    try:
        async with websockets.connect(url) as ws:
            await ws.send(_ws_request(device["token"]))
            rejected = json.loads(await ws.recv())
            assert rejected["error"]["data"]["reason"] == "connection-disabled"
            with pytest.raises(websockets.ConnectionClosedError):
                await ws.recv()
            assert ws.close_code == 1008
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_revocation_repeats_cancellation_until_stream_exits(
    short_tmp: Path, monkeypatch,
) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    connection, device = connections.create_connection("Phone")
    server._ws_auth_recheck = 0.05
    server._ws_revocation_retry = 0.05
    started = asyncio.Event()
    cancelled_twice = asyncio.Event()
    cancellations = 0

    async def stubborn_stream(_params, _server, _send):
        nonlocal cancellations
        started.set()
        while True:
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancellations += 1
                if cancellations == 1:
                    continue
                cancelled_twice.set()
                raise

    server.register_stream("host.wait", stubborn_stream)
    ws = await websockets.connect(url)
    try:
        await ws.send(json.dumps({
            "id": "wait", "method": "host.wait",
            "params": {"auth_token": device["token"]},
        }))
        await asyncio.wait_for(started.wait(), timeout=1)
        assert connections.revoke_device(connection["id"], device["id"])
        await asyncio.wait_for(cancelled_twice.wait(), timeout=1)
        await asyncio.sleep(0)
        assert server._ws_by_device == {}
        assert server._ws_rpc_counts == {}
        assert server.websocket_status()["revoked_connections"] == 1
    finally:
        await ws.close()
        await server.stop()


@pytest.mark.asyncio
async def test_stop_cancels_live_websocket_streams(
    short_tmp: Path, monkeypatch,
) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    _connection, device = connections.create_connection("Phone")
    started = 0
    all_started = asyncio.Event()
    cancelled = 0

    async def live_stream(_params, _server, _send):
        nonlocal started, cancelled
        started += 1
        if started == 8:
            all_started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled += 1
            raise

    server.register_stream("host.wait", live_stream)
    sockets = [await websockets.connect(url) for _ in range(8)]
    server_connections = list(server._ws_connections)
    try:
        for index, ws in enumerate(sockets):
            await ws.send(json.dumps({
                "id": str(index), "method": "host.wait",
                "params": {"auth_token": device["token"]},
            }))
        await asyncio.wait_for(all_started.wait(), timeout=1)

        await asyncio.wait_for(server.stop(), timeout=2)

        assert cancelled == 8
        assert server._ws_connections == set()
        assert server._ws_by_device == {}
        assert server._ws_rpc_counts == {}
        assert all(connection.transport.is_closing() for connection in server_connections)
        assert all(ws.close_code == 1001 for ws in sockets)
    finally:
        for ws in sockets:
            await ws.close()
        await server.stop()


@pytest.mark.asyncio
async def test_connection_revocation_closes_devices_concurrently(short_tmp: Path) -> None:
    import asyncio

    class SlowSocket:
        async def close(self, **_kwargs):
            await asyncio.sleep(0.1)

    server = host_server.Server(home=short_tmp)
    first = SlowSocket()
    second = SlowSocket()
    server._ws_by_device[("connection", "first")].add(first)
    server._ws_by_device[("connection", "second")].add(second)

    started = asyncio.get_running_loop().time()
    closed = await server.close_connection_websockets("connection")
    elapsed = asyncio.get_running_loop().time() - started

    assert closed == 2
    assert elapsed < 0.18


@pytest.mark.asyncio
async def test_connection_revocation_does_not_cancel_calling_handler(short_tmp: Path) -> None:
    import asyncio

    class Socket:
        async def close(self, **_kwargs):
            return None

    server = host_server.Server(home=short_tmp)
    socket = Socket()

    async def revoke_self():
        task = asyncio.current_task()
        server._ws_by_device[("connection", "device")].add(socket)
        server._ws_tasks[socket] = task
        return await server.close_connection_websockets("connection")

    assert await revoke_self() == 1


@pytest.mark.asyncio
async def test_sockets_waiting_for_their_first_frame_are_capped_per_source(
    short_tmp: Path, monkeypatch,
) -> None:
    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    server._ws_max_preauth_per_source = 1
    try:
        first = await websockets.connect(url)
        second = await websockets.connect(url)
        with pytest.raises(websockets.ConnectionClosed):
            await asyncio.wait_for(second.recv(), timeout=2)
        assert second.close_code == 1013
        assert server.websocket_status()["preauth_rejected"] == 1
        await first.close()
        for _ in range(50):
            if not server._ws_preauth:
                break
            await asyncio.sleep(0.02)
        assert not server._ws_preauth
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_a_silent_socket_counts_against_its_source(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.alp.rate_limit import RateLimiter

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    server._ws_auth_timeout = 0.05
    server._ws_auth_failures = RateLimiter(default_per_minute=1)
    try:
        async with websockets.connect(url) as ws:
            with pytest.raises(websockets.ConnectionClosedError):
                await ws.recv()
        async with websockets.connect(url) as ws:
            with pytest.raises(websockets.ConnectionClosedError):
                await ws.recv()
            assert ws.close_code == 1013
        assert server.websocket_status()["auth_rate_limited"] == 1
        assert not server._ws_preauth
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_the_daemon_wide_preauth_cap_holds_across_sources(
    short_tmp: Path, monkeypatch,
) -> None:
    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    server._ws_max_preauth = 1
    server._ws_preauth["198.51.100.7"] = 1
    try:
        ws = await websockets.connect(url)
        with pytest.raises(websockets.ConnectionClosed):
            await asyncio.wait_for(ws.recv(), timeout=2)
        assert ws.close_code == 1013
        assert server.websocket_status()["preauth_rejected"] == 1
    finally:
        await server.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize("frame", ["not json", "[1, 2]", "[" * 30_000 + "]" * 30_000, "[" * 200_000 + "]" * 200_000])
async def test_a_garbage_first_frame_counts_against_its_source(
    short_tmp: Path, monkeypatch, frame: str,
) -> None:
    from alpi.alp.rate_limit import RateLimiter

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    server._ws_auth_failures = RateLimiter(default_per_minute=1)
    try:
        async with websockets.connect(url, max_size=None) as ws:
            await ws.send(frame)
            with pytest.raises(websockets.ConnectionClosed):
                while True:
                    await ws.recv()
        async with websockets.connect(url) as ws:
            with pytest.raises(websockets.ConnectionClosed):
                await ws.recv()
            assert ws.close_code == 1013
        assert not server._ws_preauth
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_a_clean_close_before_the_first_frame_costs_nothing(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.alp.rate_limit import RateLimiter

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    server._ws_auth_failures = RateLimiter(default_per_minute=1)
    try:
        for _ in range(3):
            ws = await websockets.connect(url)
            await ws.close()
        for _ in range(50):
            if not server._ws_preauth:
                break
            await asyncio.sleep(0.02)
        assert not server._ws_auth_failures.exceeded("127.0.0.1")
        assert not server._ws_preauth
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_a_large_first_frame_is_parsed_only_after_its_token_authenticates(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    _, device = connections.create_connection("Javi")
    parsed: list[int] = []
    original = host_server.json.loads

    def counting_loads(text, *a, **kw):
        if len(text) > host_server._PREAUTH_PARSE_CHARS:
            parsed.append(len(text))
        return original(text, *a, **kw)

    monkeypatch.setattr(host_server.json, "loads", counting_loads)
    padding = "x" * (host_server._PREAUTH_PARSE_CHARS + 10)
    try:
        for token in ("not-a-real-token", None):
            params = {"value": padding, **({"auth_token": token} if token else {})}
            async with websockets.connect(url) as ws:
                await ws.send(json.dumps({"id": "big", "method": "host.ping", "params": params}))
                reply = json.loads(await ws.recv())
                assert reply["error"]["message"] == "auth-failed"
        assert parsed == []
        async with websockets.connect(url) as ws:
            await ws.send(_ws_request(device["token"], "ok", value=padding))
            assert json.loads(await ws.recv())["result"] == {"pong": padding}
        assert parsed
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_a_large_first_frame_from_a_disabled_connection_keeps_its_reason(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    row, device = connections.create_connection("Javi")
    connections.update_connection(row["id"], status="disabled")
    padding = "x" * (host_server._PREAUTH_PARSE_CHARS + 10)
    try:
        async with websockets.connect(url) as ws:
            await ws.send(_ws_request(device["token"], "big", value=padding))
            reply = json.loads(await ws.recv())
        assert reply["error"]["message"] == "auth-failed"
        assert reply["error"]["data"]["reason"] == "connection-disabled"
        assert not server._ws_auth_failures.exceeded("127.0.0.1")
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_a_large_first_frame_is_authorised_by_the_token_it_actually_carries(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    _, device = connections.create_connection("Javi")
    padding = "x" * (host_server._PREAUTH_PARSE_CHARS + 10)
    good = device["token"]
    frames = [
        '{"id":"a","method":"host.ping","params":{"auth_token":"%s","auth_token":"%s","v":"%s"}}' % (good, good, padding),
        '{"id":"b","method":"host.ping","params":{"v":"%s"},"x":{"auth_token":"%s"}}' % (padding, good),
    ]
    try:
        for frame in frames:
            async with websockets.connect(url) as ws:
                await ws.send(frame)
                reply = json.loads(await ws.recv())
                assert reply["error"]["message"] == "auth-failed"
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_an_abnormal_drop_before_the_first_frame_counts_against_its_source(
    short_tmp: Path, monkeypatch,
) -> None:
    from alpi.alp.rate_limit import RateLimiter

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    server._ws_auth_failures = RateLimiter(default_per_minute=1)
    try:
        ws = await websockets.connect(url)
        ws.transport.abort()
        for _ in range(50):
            if server._ws_auth_failures.exceeded("127.0.0.1"):
                break
            await asyncio.sleep(0.02)
        assert server._ws_auth_failures.exceeded("127.0.0.1")
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_a_refused_request_names_where_it_came_from(short_tmp: Path, monkeypatch, caplog) -> None:
    import logging

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    try:
        with caplog.at_level(logging.WARNING, logger="alpi.host.server"):
            async with websockets.connect(url) as ws:
                await ws.send(json.dumps({"id": "x", "method": "rpc.discover", "params": {}}))
                await ws.recv()
        lines = [r.getMessage() for r in caplog.records]
        assert "host websocket refused: no token sent [rpc.discover] (from=127.0.0.1)" in lines, lines
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_a_rate_limited_source_is_logged_once_a_minute(short_tmp: Path, monkeypatch, caplog) -> None:
    import logging

    from alpi.alp.rate_limit import RateLimiter

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    server._ws_auth_failures = RateLimiter(default_per_minute=1)
    server._ws_auth_failures.admit("127.0.0.1", None)
    try:
        with caplog.at_level(logging.WARNING, logger="alpi.host.server"):
            for _ in range(5):
                async with websockets.connect(url) as ws:
                    with pytest.raises(websockets.ConnectionClosed):
                        await ws.recv()
        refused = [r.getMessage() for r in caplog.records if "websocket refused" in r.getMessage()]
        assert refused == ["host websocket refused: source rate-limited after authentication failures (from=127.0.0.1)"]
    finally:
        await server.stop()


def test_an_untrusted_forwarded_for_is_shown_sanitised_but_never_keys_the_limits() -> None:
    import ipaddress

    class Headers(dict):
        pass

    class Ws:
        remote_address = ("10.5.0.20", 4000)
        request = type("R", (), {"headers": Headers({"X-Forwarded-For": "203.0.113.5\n<script>, 10.0.0.1"})})()

    source = host_server._ws_source(Ws())
    assert source == "10.5.0.20"
    assert host_server._ws_origin(Ws(), source) == "10.5.0.20"
    Ws.request.headers["X-Forwarded-For"] = "203.0.113.5, 10.0.0.1"
    assert host_server._ws_origin(Ws(), source) == "10.5.0.20 forwarded-for=203.0.113.5,10.0.0.1"
    trusted = (ipaddress.ip_network("10.5.0.0/16"),)
    assert host_server._ws_origin(Ws(), "203.0.113.5", trusted) == "203.0.113.5"


@pytest.mark.asyncio
async def test_a_client_cannot_forge_a_log_line_through_the_method(short_tmp: Path, monkeypatch, caplog) -> None:
    import logging

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    forged = "x, from=8.8.8.8)\n2026-11-11 10:00:00,000 WARNING alpi.host.server host auth-failed: invalid token (from=9.9.9.9)\x1b[2K"
    try:
        with caplog.at_level(logging.WARNING, logger="alpi.host.server"):
            async with websockets.connect(url) as ws:
                await ws.send(json.dumps({"id": "x", "method": forged, "params": {}}))
                await ws.recv()
        lines = [r.getMessage() for r in caplog.records]
        assert "host websocket refused: no token sent [?] (from=127.0.0.1)" in lines, lines
        assert not any("\n" in line or "\x1b" in line or "8.8.8.8" in line for line in lines)
    finally:
        await server.stop()


def test_a_rotating_forwarded_for_header_cannot_bypass_the_once_a_minute_line(short_tmp: Path, caplog) -> None:
    import logging

    server = host_server.Server(home=short_tmp)
    with caplog.at_level(logging.WARNING, logger="alpi.host.server"):
        for n in range(50):
            server._log_rejection("source rate-limited after authentication failures", "127.0.0.1", f"127.0.0.1 forwarded-for=10.0.{n}.1")
    assert len([r for r in caplog.records if "websocket refused" in r.getMessage()]) == 1


def test_refusal_lines_are_capped_across_all_sources(short_tmp: Path, caplog, monkeypatch) -> None:
    import logging

    clock = [1000.0]
    monkeypatch.setattr(host_server.time, "monotonic", lambda: clock[0])
    server = host_server.Server(home=short_tmp)
    with caplog.at_level(logging.WARNING, logger="alpi.host.server"):
        for n in range(host_server._REJECTION_LOG_PER_MINUTE + 50):
            server._log_rejection("no token sent", f"198.51.{n // 250}.{n % 250}", "x")
        clock[0] += 61
        server._log_rejection("no token sent", "203.0.113.9", "203.0.113.9")
    messages = [r.getMessage() for r in caplog.records]
    assert sum("no token sent" in m for m in messages) == host_server._REJECTION_LOG_PER_MINUTE + 1
    assert any(m.startswith("host websocket refused: 50 more refusals were not logged in the minute from ") for m in messages)


@pytest.mark.asyncio
async def test_the_shared_preauth_cap_does_not_blame_the_caller(short_tmp: Path, monkeypatch, caplog) -> None:
    import logging

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    server._ws_max_preauth = 1
    server._ws_preauth["198.51.100.7"] = 1
    try:
        with caplog.at_level(logging.WARNING, logger="alpi.host.server"):
            ws = await websockets.connect(url)
            with pytest.raises(websockets.ConnectionClosed):
                await asyncio.wait_for(ws.recv(), timeout=2)
        assert any("daemon-wide unauthenticated socket limit reached" in r.getMessage() for r in caplog.records)
    finally:
        await server.stop()



@pytest.mark.parametrize("header", [
    "fe80::1%x) host websocket refused: invalid token [host.ping] (from=198.51.100.7",
    "fe80::1%eth0",
    "203.0.113.5, fe80::1%\udc85",
])
def test_a_scope_id_in_forwarded_for_never_reaches_the_log_or_the_limits(header: str) -> None:
    import ipaddress

    class Ws:
        remote_address = ("203.0.113.9", 4000)
        request = type("R", (), {"headers": {"X-Forwarded-For": header}})()

    assert host_server._ws_origin(Ws(), "203.0.113.9") == "203.0.113.9"
    trusted = (ipaddress.ip_network("203.0.113.9/32"),)
    key = host_server._ws_source(Ws(), trusted)
    assert "%" not in key and "(" not in key


@pytest.mark.asyncio
async def test_a_large_first_frame_with_a_disabled_token_is_logged_as_such(short_tmp: Path, monkeypatch, caplog) -> None:
    import logging

    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    row, device = connections.create_connection("Javi")
    connections.update_connection(row["id"], status="disabled")
    padding = "x" * (host_server._PREAUTH_PARSE_CHARS + 10)
    try:
        with caplog.at_level(logging.WARNING, logger="alpi.host.server"):
            async with websockets.connect(url) as ws:
                await ws.send(_ws_request(device["token"], "big", value=padding))
                await ws.recv()
        assert any(r.getMessage().startswith("host websocket refused: connection disabled") for r in caplog.records)
    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_a_slow_request_does_not_hold_the_requests_behind_it_on_the_same_socket(short_tmp: Path, monkeypatch) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    _connection, device = connections.create_connection("Team")
    release = asyncio.Event()
    finished: list[str] = []

    async def slow(params, _server):
        await release.wait()
        finished.append(str(params.get("tag")))
        return {"slow": True}

    def slow_request(name: str) -> str:
        return json.dumps({"id": name, "method": "host.slow", "params": {"auth_token": device["token"], "tag": name}})

    server.register("host.slow", slow)
    server._ws_max_rpcs_per_device = 3
    ws = await websockets.connect(url)
    try:
        await ws.send(slow_request("slow"))
        await ws.send(_ws_request(device["token"], "fast-1"))
        await ws.send(_ws_request(device["token"], "fast-2"))
        first = [json.loads(await asyncio.wait_for(ws.recv(), timeout=2)) for _ in range(2)]
        assert sorted(reply["id"] for reply in first) == ["fast-1", "fast-2"] and all(reply["result"]["pong"] for reply in first)

        for name in ("slow-2", "slow-3", "over"):
            await ws.send(slow_request(name))
        refused = json.loads(await asyncio.wait_for(ws.recv(), timeout=2))
        assert refused["id"] == "over" and refused["error"]["message"] == "too-many-requests"

        release.set()
        done = [json.loads(await asyncio.wait_for(ws.recv(), timeout=2)) for _ in range(3)]
        assert sorted(reply["id"] for reply in done) == ["slow", "slow-2", "slow-3"] and all(reply["result"]["slow"] for reply in done)

        release.clear()
        await ws.send(slow_request("left"))
        async def until(reached) -> None:
            while not reached():
                await asyncio.sleep(0.01)

        await asyncio.wait_for(until(lambda: server._ws_rpc_counts != {}), timeout=2)
        await ws.close()
        release.set()
        await asyncio.wait_for(until(lambda: "left" in finished), timeout=2)
        await asyncio.sleep(0.05)
        assert server._ws_rpc_counts == {}
    finally:
        release.set()
        await ws.close()
        await server.stop()


@pytest.mark.asyncio
async def test_revoking_a_device_cancels_the_requests_it_has_in_flight(short_tmp: Path, monkeypatch) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    connection, device = connections.create_connection("Team")
    server._ws_auth_recheck = 0.05
    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def slow(_params, _server):
        started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.set()
            raise

    server.register("host.slow", slow)
    ws = await websockets.connect(url)
    try:
        await ws.send(json.dumps({"id": "slow", "method": "host.slow", "params": {"auth_token": device["token"]}}))
        await asyncio.wait_for(started.wait(), timeout=2)
        assert connections.revoke_device(connection["id"], device["id"])
        with pytest.raises(websockets.ConnectionClosedError):
            await asyncio.wait_for(ws.recv(), timeout=2)
        assert ws.close_code == 1008
        await asyncio.wait_for(cancelled.wait(), timeout=2)
        await asyncio.sleep(0.05)
        assert server._ws_rpc_counts == {}
    finally:
        await ws.close()
        await server.stop()


@pytest.mark.asyncio
async def test_a_request_that_crashes_beside_others_answers_and_leaves_the_socket_open(short_tmp: Path, monkeypatch) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    _connection, device = connections.create_connection("Team")
    real = server._handle_request

    async def crashing(line, send, **kwargs):
        if '"host.boom"' in line:
            raise RuntimeError("after the handler")
        await real(line, send, **kwargs)

    monkeypatch.setattr(server, "_handle_request", crashing)
    ws = await websockets.connect(url)
    try:
        await ws.send(_ws_request(device["token"], "first"))
        assert json.loads(await asyncio.wait_for(ws.recv(), timeout=2))["id"] == "first"
        await ws.send(json.dumps({"id": "boom", "method": "host.boom", "params": {"auth_token": device["token"]}}))
        failed = json.loads(await asyncio.wait_for(ws.recv(), timeout=2))
        assert failed == {"id": "boom", "error": {"code": -32603, "message": "internal-error"}}
        await ws.send(_ws_request(device["token"], "after"))
        assert json.loads(await asyncio.wait_for(ws.recv(), timeout=2))["id"] == "after"
    finally:
        await ws.close()
        await server.stop()


@pytest.mark.asyncio
async def test_a_stream_still_holds_its_socket_in_order(short_tmp: Path, monkeypatch) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    _connection, device = connections.create_connection("Team")
    release = asyncio.Event()

    async def wait_stream(_params, _server, send):
        await release.wait()
        await send({"done": True})

    server.register_stream("host.wait", wait_stream)
    ws = await websockets.connect(url)
    try:
        await ws.send(json.dumps({"id": "stream", "method": "host.wait", "params": {"auth_token": device["token"]}}))
        await ws.send(_ws_request(device["token"], "after"))
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(ws.recv(), timeout=0.3)
        release.set()
        assert json.loads(await ws.recv()) == {"id": "stream", "done": True}
        assert json.loads(await ws.recv())["id"] == "after"
    finally:
        release.set()
        await ws.close()
        await server.stop()


@pytest.mark.asyncio
async def test_stopping_the_server_cancels_the_requests_in_flight(short_tmp: Path, monkeypatch) -> None:
    import asyncio
    from alpi.host import connections

    server, url = await _start_security_test_server(short_tmp, monkeypatch)
    _connection, device = connections.create_connection("Team")
    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def slow(_params, _server):
        started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.set()
            raise

    server.register("host.slow", slow)
    ws = await websockets.connect(url)
    try:
        await ws.send(json.dumps({"id": "slow", "method": "host.slow", "params": {"auth_token": device["token"]}}))
        await asyncio.wait_for(started.wait(), timeout=2)
    finally:
        await server.stop()
        await ws.close()
    assert cancelled.is_set() and server._ws_requests == set() and server._ws_rpc_counts == {}

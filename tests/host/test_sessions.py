"""``data.sessions.list`` + ``data.session.read`` — plaintext session
metadata served from the local control plane."""

from __future__ import annotations

import json
from pathlib import Path
import os

import pytest

from alpi.host import server as host_server
from alpi.host import handlers as data_handlers
from alpi.host import sessions as data_sessions


@pytest.fixture(autouse=True)
def _fresh_row_cache():
    data_sessions._clear_row_cache()
    data_sessions._clear_payload_cache()
    yield
    data_sessions._clear_row_cache()
    data_sessions._clear_payload_cache()


def _seed_session(
    home: Path,
    sid: str,
    first_user: str,
    started_at: float = 1714000000.0,
    last_turn_at: float | None = None,
    connection_id: str = "host",
) -> Path:
    p = home / "sessions" / f"{sid}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    turn_at = last_turn_at if last_turn_at is not None else started_at
    payload = {
        "id": sid,
        "model": "openrouter/x",
        "started_at": started_at,
        "input_tokens": 10,
        "output_tokens": 20,
        "cost_usd": 0.001,
        "connection_id": connection_id,
        "last_ctx_tokens": 5,
        "turns": [
            {"at": turn_at, "user": first_user, "assistant": "ok", "tools": []},
        ],
    }
    p.write_text(json.dumps(payload), encoding="utf-8")
    return p


def test_list_sessions_skips_underscore_prefixed(tmp_path: Path) -> None:
    _seed_session(tmp_path, "abc", "hello world")
    _seed_session(tmp_path, "_gateway_map", "")
    (tmp_path / "sessions" / "._abc.json").write_text("{}", encoding="utf-8")
    rows = data_sessions.list_sessions(tmp_path)
    assert [r["id"] for r in rows] == ["abc"]


def test_count_sessions_ignores_sidecars_hidden_and_appledouble(tmp_path: Path) -> None:
    _seed_session(tmp_path, "abc", "hello world")
    d = tmp_path / "sessions"
    (d / "_events_abc.jsonl").write_text("frame\n", encoding="utf-8")
    (d / "_gateway_map.json").write_text("{}", encoding="utf-8")
    (d / "._abc.json").write_text("{}", encoding="utf-8")
    (d / ".hidden.json").write_text("{}", encoding="utf-8")
    (d / "notes.txt").write_text("{}", encoding="utf-8")

    assert data_sessions.count_sessions(tmp_path) == 1
    assert [r["id"] for r in data_sessions.list_sessions(tmp_path)] == ["abc"]


def test_scoped_count_reuses_bounded_rows_and_invalidates_changed_owners(tmp_path, monkeypatch) -> None:
    from alpi.host.connection_context import ConnectionContext, owns_session_row, use

    mine = _seed_large_session(tmp_path, "mine")
    mine.write_text(mine.read_text().replace('{"id":', '{"connection_id":"conn_a","device_id":"dev_a","id":', 1))
    foreign = _seed_session(tmp_path, "foreign", "other", connection_id="conn_b")
    original_loads = data_sessions.json.loads

    def bounded_loads(src, *args, **kwargs):
        if isinstance(src, str) and len(src) > 1_000_000:
            raise AssertionError("large session JSON was fully parsed")
        return original_loads(src, *args, **kwargs)

    monkeypatch.setattr(data_sessions.json, "loads", bounded_loads)
    with use(ConnectionContext("conn_a", "dev_a", "remote", "member", session_scope="device")):
        assert data_sessions.count_sessions(tmp_path, can_read=owns_session_row) == 1
        data_sessions._clear_row_cache()
        assert data_sessions.count_sessions(tmp_path, can_read=owns_session_row) == 1
        data = json.loads(foreign.read_text())
        data.update(connection_id="conn_a", device_id="dev_a")
        foreign.write_text(json.dumps(data))
        assert data_sessions.count_sessions(tmp_path, can_read=owns_session_row) == 2
        foreign.unlink()
        assert data_sessions.count_sessions(tmp_path, can_read=owns_session_row) == 1
    assert data_sessions.count_sessions(tmp_path) == 1


def test_list_sessions_tolerates_corrupt_started_at(tmp_path: Path) -> None:
    """One session JSON with a non-numeric ``started_at`` must not nuke
    the whole listing. The bad row falls back to mtime; good rows are
    untouched."""
    _seed_session(tmp_path, "good", "fine chat", started_at=1_714_000_000.0)
    bad = tmp_path / "sessions" / "bad.json"
    bad.write_text(
        json.dumps({
            "id": "bad",
            "model": "openrouter/x",
            "started_at": "not-a-number",
            "turns": [{"at": "also-bad", "user": "hi", "assistant": "ok"}],
        }),
        encoding="utf-8",
    )

    rows = data_sessions.list_sessions(tmp_path)
    by_id = {r["id"]: r for r in rows}
    assert set(by_id.keys()) == {"good", "bad"}
    assert by_id["good"]["updated_at"] == 1_714_000_000.0
    assert by_id["bad"]["updated_at"] > 0


def test_session_recency_uses_the_turn_end_not_its_start(tmp_path: Path) -> None:
    p = tmp_path / "sessions" / "long.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({
        "id": "long",
        "model": "openrouter/x",
        "started_at": 1_714_000_000.0,
        "turns": [{
            "at": 1_714_000_000.0,
            "ended_at": 1_714_001_532.0,
            "user": "research this",
            "assistant": "done",
            "tools": [],
        }],
    }), encoding="utf-8")

    row = data_sessions.list_sessions(tmp_path)[0]
    assert row["updated_at"] == pytest.approx(1_714_001_532.0)


def test_list_sessions_classifies_kinds(tmp_path: Path) -> None:
    _seed_session(tmp_path, "a", "[INBOUND IMAP] hi")
    _seed_session(tmp_path, "b", "[SCHEDULED: digest]")
    _seed_session(tmp_path, "c", "ordinary chat")
    rows = data_sessions.list_sessions(tmp_path)
    by_id = {r["id"]: r for r in rows}
    assert by_id["a"]["kind"] == "email"
    assert by_id["b"]["kind"] == "scheduled"
    assert by_id["c"]["kind"] == "chat"


def test_list_sessions_limit_reads_recent_first(tmp_path: Path) -> None:
    _seed_session(tmp_path, "old", "old chat", started_at=1_714_000_000.0)
    _seed_session(tmp_path, "new", "new chat", started_at=1_714_000_001.0)
    rows = data_sessions.list_sessions(tmp_path, limit=1)
    assert [r["id"] for r in rows] == ["new"]


def test_list_sessions_exposes_first_and_last_turn_previews(tmp_path: Path) -> None:
    """first_user keeps the THREAD TOPIC (oldest turn); last_user / last_assistant track the MOST RECENT turn (mobile inbox preview)."""
    sid = "multi"
    p = tmp_path / "sessions" / f"{sid}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({
        "id": sid,
        "model": "openrouter/x",
        "started_at": 1_714_000_000.0,
        "turns": [
            {"at": 1_714_000_000.0, "user": "what is the weather", "assistant": "sunny"},
            {"at": 1_714_000_500.0, "user": "and tomorrow",        "assistant": "rain"},
        ],
    }), encoding="utf-8")

    row = next(r for r in data_sessions.list_sessions(tmp_path) if r["id"] == sid)
    assert row["first_user"] == "what is the weather"
    assert row["last_user"] == "and tomorrow"
    assert row["last_assistant"] == "rain"
    assert row["turn_count"] == 2


def test_list_sessions_first_equals_last_for_single_turn(tmp_path: Path) -> None:
    _seed_session(tmp_path, "single", "hola")
    row = next(r for r in data_sessions.list_sessions(tmp_path) if r["id"] == "single")
    assert row["first_user"] == "hola"
    assert row["last_user"] == "hola"
    assert row["last_assistant"] == "ok"


def test_list_sessions_handles_assistantless_last_turn(tmp_path: Path) -> None:
    """Mid-stream session: last turn missing the `assistant` key → `last_assistant` empty, `last_user` still surfaced."""
    sid = "mid"
    p = tmp_path / "sessions" / f"{sid}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({
        "id": sid,
        "model": "openrouter/x",
        "started_at": 1_714_000_000.0,
        "turns": [
            {"at": 1_714_000_000.0, "user": "hello", "assistant": "hi"},
            {"at": 1_714_000_500.0, "user": "siguiente pregunta"},
        ],
    }), encoding="utf-8")

    row = next(r for r in data_sessions.list_sessions(tmp_path) if r["id"] == sid)
    assert row["last_user"] == "siguiente pregunta"
    assert row["last_assistant"] == ""


def test_list_sessions_empty_turns_gives_empty_previews(tmp_path: Path) -> None:
    p = tmp_path / "sessions" / "empty.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({
        "id": "empty", "model": "x", "started_at": 1_714_000_000.0, "turns": [],
    }), encoding="utf-8")
    row = next(r for r in data_sessions.list_sessions(tmp_path) if r["id"] == "empty")
    assert row["first_user"] == ""
    assert row["last_user"] == ""
    assert row["last_assistant"] == ""


def test_list_sessions_orders_by_content_not_filesystem_mtime(tmp_path: Path) -> None:
    old = _seed_session(
        tmp_path, "old", "older chat",
        started_at=1_714_000_000.0, last_turn_at=1_714_000_500.0,
    )
    new = _seed_session(
        tmp_path, "new", "newer chat",
        started_at=1_714_001_000.0, last_turn_at=1_714_002_000.0,
    )
    os.utime(new, ns=(1_500_000_000_000_000_000, 1_500_000_000_000_000_000))
    os.utime(old, ns=(1_900_000_000_000_000_000, 1_900_000_000_000_000_000))
    rows = data_sessions.list_sessions(tmp_path)
    assert [r["id"] for r in rows] == ["new", "old"]
    by_id = {r["id"]: r for r in rows}
    assert by_id["new"]["updated_at"] == pytest.approx(1_714_002_000.0)
    assert by_id["old"]["updated_at"] == pytest.approx(1_714_000_500.0)


@pytest.mark.asyncio
async def test_sessions_list_accepts_limit_param(
    tmp_path: Path, monkeypatch,
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    _seed_session(home, "a", "older")
    _seed_session(home, "b", "newer")
    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda p: home)

    response = await srv._dispatch({
        "id": "r",
        "method": "host.sessions.list",
        "params": {"profile": "default", "limit": 1},
    })

    assert len(response["result"]["sessions"]) == 1


def test_read_session_returns_full_payload(tmp_path: Path) -> None:
    _seed_session(tmp_path, "abc", "hello")
    data = data_sessions.read_session(tmp_path, "abc")
    assert data["id"] == "abc"
    assert data["turns"][0]["user"] == "hello"


def test_read_session_missing_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        data_sessions.read_session(tmp_path, "nope")


def _count_payload_parses(monkeypatch) -> dict[str, int]:
    import alpi.session as session_mod

    calls = {"n": 0}
    orig = session_mod.normalize_payload

    def counting(data):
        calls["n"] += 1
        return orig(data)

    monkeypatch.setattr(session_mod, "normalize_payload", counting)
    return calls


def test_read_session_parses_once_until_the_file_changes(
    tmp_path: Path, monkeypatch,
) -> None:
    p = _seed_session(tmp_path, "abc", "hello")
    calls = _count_payload_parses(monkeypatch)

    first = data_sessions.read_session(tmp_path, "abc")
    second = data_sessions.read_session(tmp_path, "abc")
    assert calls["n"] == 1
    assert second == first

    payload = json.loads(p.read_text(encoding="utf-8"))
    payload["turns"].append({"at": 1714000100.0, "user": "again", "assistant": "yes", "tools": []})
    p.write_text(json.dumps(payload), encoding="utf-8")

    third = data_sessions.read_session(tmp_path, "abc")
    assert calls["n"] == 2
    assert third["turns"][-1]["user"] == "again"


def test_read_session_cached_turns_are_mutation_safe(tmp_path: Path) -> None:
    p = tmp_path / "sessions" / "abc.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({
        "id": "abc",
        "started_at": 1714000000.0,
        "turns": [{
            "at": 1714000000.0,
            "user": "hello",
            "assistant": "ok",
            "tools": [{"name": "recall", "args": json.dumps({"q": "x"}), "result": "r"}],
        }],
    }), encoding="utf-8")

    first = data_sessions.read_session(tmp_path, "abc")
    first["turns"][0]["unfinished"] = True
    first["turns"][0]["tools"].append({"name": "injected"})
    first["turns"][0]["tools"][0]["args"]["q"] = "poisoned"
    first["turns"].append({"user": "injected"})

    second = data_sessions.read_session(tmp_path, "abc")
    assert "unfinished" not in second["turns"][0]
    assert len(second["turns"]) == 1
    assert [tl["name"] for tl in second["turns"][0]["tools"]] == ["recall"]
    assert second["turns"][0]["tools"][0]["args"] == {"q": "x"}


def test_read_session_slice_windows_are_mutation_safe(tmp_path: Path) -> None:
    p = tmp_path / "sessions" / "abc.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({
        "id": "abc",
        "started_at": 1714000000.0,
        "turns": [
            {"at": 1714000000.0 + i, "user": f"u{i}", "assistant": "ok", "tools": []}
            for i in range(5)
        ],
    }), encoding="utf-8")

    data, total, offset, first_user = data_sessions.read_session_slice(
        tmp_path, "abc", tail_turns=2,
    )
    assert total == 5
    assert offset == 3
    assert first_user == "u0"
    assert [t["user"] for t in data["turns"]] == ["u3", "u4"]

    data["turns"][0]["unfinished"] = True
    data["turns"][0]["tools"].append({"name": "injected"})

    again, _, _, _ = data_sessions.read_session_slice(tmp_path, "abc", tail_turns=2)
    assert "unfinished" not in again["turns"][0]
    assert again["turns"][0]["tools"] == []


def test_list_sessions_survives_restart_via_disk_index(
    tmp_path: Path, monkeypatch,
) -> None:
    for sid in ("aaa", "bbb", "ccc"):
        _seed_session(tmp_path, sid, f"hi {sid}")

    warm = data_sessions.list_sessions(tmp_path)
    assert len(warm) == 3
    index_path = tmp_path / "sessions" / "_index.json"
    assert index_path.exists()

    computes = {"n": 0}
    orig = data_sessions._compute_row

    def counting(p, stats):
        computes["n"] += 1
        return orig(p, stats)

    monkeypatch.setattr(data_sessions, "_compute_row", counting)
    data_sessions._clear_row_cache()

    cold = data_sessions.list_sessions(tmp_path)
    assert computes["n"] == 0
    assert cold == warm


def test_disk_index_recomputes_changed_and_prunes_deleted(
    tmp_path: Path, monkeypatch,
) -> None:
    changed = _seed_session(tmp_path, "aaa", "hi aaa")
    _seed_session(tmp_path, "bbb", "hi bbb")
    _seed_session(tmp_path, "ccc", "hi ccc")
    data_sessions.list_sessions(tmp_path)

    payload = json.loads(changed.read_text(encoding="utf-8"))
    payload["turns"][0]["user"] = "hi aaa v2"
    changed.write_text(json.dumps(payload), encoding="utf-8")
    (tmp_path / "sessions" / "ccc.json").unlink()

    computes = {"n": 0}
    orig = data_sessions._compute_row

    def counting(p, stats):
        computes["n"] += 1
        return orig(p, stats)

    monkeypatch.setattr(data_sessions, "_compute_row", counting)
    data_sessions._clear_row_cache()

    rows = data_sessions.list_sessions(tmp_path)
    assert computes["n"] == 1
    assert {r["id"] for r in rows} == {"aaa", "bbb"}
    assert next(r for r in rows if r["id"] == "aaa")["first_user"] == "hi aaa v2"

    index = json.loads((tmp_path / "sessions" / "_index.json").read_text(encoding="utf-8"))
    assert set(index["rows"]) == {"aaa.json", "bbb.json"}


def test_disk_index_prunes_every_row_when_sessions_become_empty(tmp_path: Path) -> None:
    session = _seed_session(tmp_path, "abc", "hello")
    data_sessions.list_sessions(tmp_path)
    session.unlink()
    data_sessions._clear_row_cache()

    assert data_sessions.list_sessions(tmp_path) == []

    index = json.loads((tmp_path / "sessions" / "_index.json").read_text(encoding="utf-8"))
    assert index["rows"] == {}


def test_disk_index_never_listed_and_corruption_is_recoverable(tmp_path: Path) -> None:
    _seed_session(tmp_path, "abc", "hello")
    data_sessions.list_sessions(tmp_path)

    (tmp_path / "sessions" / "_index.json").write_text("{not json", encoding="utf-8")
    data_sessions._clear_row_cache()

    rows = data_sessions.list_sessions(tmp_path)
    assert [r["id"] for r in rows] == ["abc"]
    index = json.loads((tmp_path / "sessions" / "_index.json").read_text(encoding="utf-8"))
    assert set(index["rows"]) == {"abc.json"}


@pytest.mark.asyncio
async def test_data_session_read_method_not_found_for_unknown_id(
    tmp_path: Path, monkeypatch,
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda p: home)

    body = {"id": "r", "method": "host.session.read", "params": {"id": "missing"}}
    response = await srv._dispatch(body)
    assert response is not None
    assert response.get("error", {}).get("code") == -32004


@pytest.mark.asyncio
async def test_session_read_marks_unfinished_from_the_persisted_flag_only(
    tmp_path: Path, monkeypatch,
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    p = home / "sessions" / "mixed.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({
        "id": "mixed",
        "started_at": 1.0,
        "turns": [
            {"at": 1.0, "user": "hello", "assistant": "hi", "tools": []},
            {"at": 2.0, "user": "do research", "assistant": "", "tools": [
                {"at": 2.0, "name": "web_search", "args": {}, "result": "", "ok": True, "duration_s": 0.1},
            ]},
            {"at": 3.0, "user": "made a file", "assistant": "", "output_attachments": [{"path": "/p"}]},
            {"at": 4.0, "user": "in-flight stub", "assistant": "", "tools": []},
            {"at": 5.0, "user": "cut off mid-turn", "assistant": "", "tools": [], "interrupted": True},
        ],
    }), encoding="utf-8")
    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda p: home)

    response = await srv._dispatch({
        "id": "r", "method": "host.session.read",
        "params": {"profile": "default", "id": "mixed"},
    })
    turns = response["result"]["session"]["turns"]
    assert turns[0]["unfinished"] is False
    # Tool-only reply with no closing text: completed normally, never interrupted.
    assert turns[1]["unfinished"] is False
    assert turns[2]["unfinished"] is False
    # The in-flight stub another client can read mid-turn must not read as interrupted.
    assert turns[3]["unfinished"] is False
    assert turns[4]["unfinished"] is True


def test_list_sessions_size_bytes_sums_main_and_sidecar(tmp_path: Path) -> None:
    p = _seed_session(tmp_path, "sized", "hello")
    sidecar = tmp_path / "sessions" / "_events_sized.jsonl"
    sidecar.write_text("x" * 1000, encoding="utf-8")
    row = next(r for r in data_sessions.list_sessions(tmp_path) if r["id"] == "sized")
    assert row["size_bytes"] == p.stat().st_size + 1000


def test_list_sessions_size_bytes_works_without_sidecar(tmp_path: Path) -> None:
    p = _seed_session(tmp_path, "lonely", "hello")
    row = next(r for r in data_sessions.list_sessions(tmp_path) if r["id"] == "lonely")
    assert row["size_bytes"] == p.stat().st_size


def _seed_large_session(home: Path, sid: str = "huge") -> Path:
    p = home / "sessions" / f"{sid}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = (
        '{"id":"%s","model":"openrouter/deepseek/deepseek-v4-flash",'
        '"started_at":1714000000.0,"input_tokens":123,'
        '"output_tokens":456,"cost_usd":0.078,"last_ctx_tokens":789,'
        '"turns":[{"at":1714000001.0,"user":"summarize this large session",'
        '"assistant":"%s"}]}'
    ) % (sid, "x" * (2 * 1024 * 1024 + 32))
    p.write_text(payload, encoding="utf-8")
    return p


def test_latest_chat_summary_handles_large_session_without_full_json_parse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    p = _seed_large_session(tmp_path, "huge")
    sidecar = tmp_path / "sessions" / "_events_huge.jsonl"
    sidecar.write_text("event\n", encoding="utf-8")
    original_loads = data_sessions.json.loads

    def bounded_loads(src: str, *args, **kwargs):
        if isinstance(src, str) and len(src) > 1_000_000:
            raise AssertionError("large session JSON was fully parsed")
        return original_loads(src, *args, **kwargs)

    monkeypatch.setattr(data_sessions.json, "loads", bounded_loads)

    row = data_sessions.latest_chat_summary(tmp_path)
    assert row is not None
    assert row["id"] == "huge"
    assert row["size_bytes"] == p.stat().st_size + sidecar.stat().st_size
    assert row["updated_at"] >= 1_714_000_000.0
    assert row["first_user"] == "summarize this large session"
    assert row["last_user"] == ""
    assert row["last_assistant"] == ""
    assert row["kind"] == "chat"
    assert row["input_tokens"] == 123
    assert row["output_tokens"] == 456
    assert row["cost_usd"] == pytest.approx(0.078)
    assert row["last_ctx_tokens"] == 789


def test_latest_chat_summary_without_a_scope_sees_every_connection(tmp_path: Path) -> None:
    _seed_session(tmp_path, "mine", "mine", started_at=1.0, connection_id="conn_a")
    _seed_session(tmp_path, "theirs", "theirs", started_at=2.0, connection_id="conn_b")

    row = data_sessions.latest_chat_summary(tmp_path)

    assert row is not None and row["id"] == "theirs"


@pytest.mark.parametrize("role", ["member", "admin"])
def test_latest_chat_summary_skips_past_a_newer_foreign_session(tmp_path: Path, role: str) -> None:
    from alpi.host.connection_context import ConnectionContext, owns_session_row, use

    _seed_session(tmp_path, "mine", "mine", started_at=1.0, connection_id="conn_a")
    _seed_session(tmp_path, "theirs", "theirs", started_at=2.0, connection_id="conn_b")

    with use(ConnectionContext("conn_a", "dev_a", "remote", role)):
        row = data_sessions.latest_chat_summary(tmp_path, can_read=owns_session_row)

    assert row is not None and row["id"] == "mine"


def test_latest_chat_summary_is_none_when_every_session_is_foreign(tmp_path: Path) -> None:
    from alpi.host.connection_context import ConnectionContext, owns_session_row, use

    _seed_session(tmp_path, "theirs", "theirs", connection_id="conn_b")

    with use(ConnectionContext("conn_a", "dev_a", "remote", "member")):
        assert data_sessions.latest_chat_summary(tmp_path, can_read=owns_session_row) is None


def test_latest_chat_summary_gives_the_local_socket_host_and_legacy_sessions(tmp_path: Path) -> None:
    from alpi.host.connection_context import owns_session_row

    (tmp_path / "sessions").mkdir(parents=True, exist_ok=True)
    (tmp_path / "sessions" / "legacy.json").write_text(json.dumps({
        "id": "legacy", "started_at": 1.0,
        "turns": [{"at": 1.0, "user": "before connections existed", "assistant": "ok"}],
    }), encoding="utf-8")
    _seed_session(tmp_path, "paired", "from a phone", started_at=3.0, connection_id="conn_b")

    row = data_sessions.latest_chat_summary(tmp_path, can_read=owns_session_row)

    assert row is not None and row["id"] == "legacy"


def test_delete_session_removes_main_and_sidecar(tmp_path: Path) -> None:
    p = _seed_session(tmp_path, "doomed", "hi")
    sidecar = tmp_path / "sessions" / "_events_doomed.jsonl"
    sidecar.write_text("frame\n", encoding="utf-8")
    assert data_sessions.delete_session(tmp_path, "doomed") is True
    assert not p.exists()
    assert not sidecar.exists()


def test_delete_session_returns_false_when_missing(tmp_path: Path) -> None:
    (tmp_path / "sessions").mkdir(parents=True, exist_ok=True)
    assert data_sessions.delete_session(tmp_path, "ghost") is False


@pytest.mark.asyncio
async def test_sessions_delete_rpc_deletes_each_id(
    tmp_path: Path, monkeypatch,
) -> None:
    from alpi.host import device_state

    home = tmp_path / "home"
    home.mkdir()
    _seed_session(home, "a", "a")
    _seed_session(home, "b", "b")
    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda p: home)
    # An omitted profile arrives as "", while the cache is keyed by (connection, device view, name) — assert the effect, not the argument.
    device_state._summary_cache[("host", "", "default")] = (float("inf"), {"latest_session": "a"})

    response = await srv._dispatch({
        "id": "r", "method": "host.sessions.delete",
        "params": {"ids": ["a", "b"]},
    })
    assert response["result"] == {"deleted": ["a", "b"], "errors": []}
    assert not (home / "sessions" / "a.json").exists()
    assert not (home / "sessions" / "b.json").exists()
    assert not [key for key in device_state._summary_cache if key[-1] == "default"]


@pytest.mark.asyncio
async def test_sessions_delete_rpc_refuses_busy_id(
    tmp_path: Path, monkeypatch,
) -> None:
    from alpi.host import chat as host_chat
    home = tmp_path / "home"
    home.mkdir()
    _seed_session(home, "busy", "hi")
    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda p: home)
    monkeypatch.setitem(host_chat._session_active, host_chat.session_key("default", "busy"), object())

    response = await srv._dispatch({
        "id": "r", "method": "host.sessions.delete",
        "params": {"profile": "default", "ids": ["busy"]},
    })
    assert response["result"] == {
        "deleted": [],
        "errors": [{"id": "busy", "code": "session-busy"}],
    }
    assert (home / "sessions" / "busy.json").exists()


@pytest.mark.asyncio
async def test_sessions_delete_rpc_reports_missing(
    tmp_path: Path, monkeypatch,
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    _seed_session(home, "real", "hi")
    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda p: home)

    response = await srv._dispatch({
        "id": "r", "method": "host.sessions.delete",
        "params": {"profile": "default", "ids": ["real", "ghost"]},
    })
    assert response["result"]["deleted"] == ["real"]
    assert response["result"]["errors"] == [{"id": "ghost", "code": "not-found"}]


@pytest.mark.asyncio
async def test_sessions_delete_rpc_rejects_invalid_id(
    tmp_path: Path, monkeypatch,
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda p: home)

    response = await srv._dispatch({
        "id": "r", "method": "host.sessions.delete",
        "params": {"profile": "default", "ids": ["../etc/passwd"]},
    })
    assert response["result"]["deleted"] == []
    assert response["result"]["errors"] == [
        {"id": "../etc/passwd", "code": "invalid-id"},
    ]


@pytest.mark.asyncio
async def test_sessions_delete_rpc_requires_non_empty_ids(
    tmp_path: Path, monkeypatch,
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda p: home)

    response = await srv._dispatch({
        "id": "r", "method": "host.sessions.delete",
        "params": {"profile": "default", "ids": []},
    })
    assert response["error"]["message"] == "invalid-params"


@pytest.mark.asyncio
async def test_profile_summary_latest_session_includes_preview_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """End-to-end: `host.profile.summaries` carries last_user + last_assistant under latest_session so the mobile inbox renders the preview without an extra RPC."""
    from alpi import config as cfg_mod
    from alpi.alp.keys import load_or_generate
    from alpi.host import device_state as host_device_state

    home = tmp_path / "h"
    home.mkdir()
    cfg = cfg_mod.Config(home=home, model="openai/gpt-5.4-mini")
    cfg_mod.save(cfg)
    load_or_generate(home)
    (home / "sessions").mkdir(exist_ok=True, parents=True)
    (home / "sessions" / "abc.json").write_text(json.dumps({
        "id": "abc",
        "started_at": 100.0,
        "turns": [
            {"at": 100.5, "user": "recuerdame X", "assistant": "listo te aviso"},
        ],
    }))
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda profile: home)

    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    resp = await srv._dispatch({
        "id": "p", "method": "host.profile.summaries", "params": {},
    })
    latest = resp["result"]["profiles"][0]["latest_session"]
    assert latest["first_user"] == "recuerdame X"
    assert latest["last_assistant"] == "listo te aviso"


@pytest.mark.asyncio
async def test_profile_summaries_counts_large_sessions_without_full_parse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from alpi import config as cfg_mod
    from alpi.alp.keys import load_or_generate
    from alpi.host import device_state as host_device_state

    home = tmp_path / "h"
    home.mkdir()
    cfg_mod.save(cfg_mod.Config(home=home, model="openai/gpt-5.4-mini"))
    load_or_generate(home)
    _seed_large_session(home, "huge")
    d = home / "sessions"
    (d / "_events_huge.jsonl").write_text("event\n", encoding="utf-8")
    (d / "._huge.json").write_text("{}", encoding="utf-8")
    original_loads = data_sessions.json.loads

    def bounded_loads(src: str, *args, **kwargs):
        if isinstance(src, str) and len(src) > 1_000_000:
            raise AssertionError("large session JSON was fully parsed")
        return original_loads(src, *args, **kwargs)

    monkeypatch.setattr(data_sessions.json, "loads", bounded_loads)
    monkeypatch.setattr(host_device_state.home_mod, "_ROOT", home)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda profile: home)

    srv = host_server.Server(home=home)
    host_device_state.register(srv)
    resp = await srv._dispatch({
        "id": "p", "method": "host.profile.summaries", "params": {},
    })

    profile = resp["result"]["profiles"][0]
    assert profile["counts"]["sessions"] == 1
    assert profile["latest_session"]["id"] == "huge"
    assert profile["latest_session"]["first_user"] == "summarize this large session"
    assert profile["latest_session"]["last_assistant"] == ""

def test_list_sessions_serves_cached_rows_without_reparsing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_session(tmp_path, "aaa", "first chat")
    _seed_session(tmp_path, "bbb", "second chat")
    first = data_sessions.list_sessions(tmp_path)

    def no_parse(*_a, **_k):
        raise AssertionError("unchanged session was re-parsed")

    monkeypatch.setattr(data_sessions.json, "loads", no_parse)
    second = data_sessions.list_sessions(tmp_path)
    assert second == first


def test_row_cache_invalidates_when_session_file_changes(tmp_path: Path) -> None:
    p = _seed_session(tmp_path, "live", "hello")
    row = next(r for r in data_sessions.list_sessions(tmp_path) if r["id"] == "live")
    assert row["last_assistant"] == "ok"

    payload = json.loads(p.read_text(encoding="utf-8"))
    payload["turns"].append({"at": 1714000100.0, "user": "more", "assistant": "changed"})
    p.write_text(json.dumps(payload), encoding="utf-8")

    row = next(r for r in data_sessions.list_sessions(tmp_path) if r["id"] == "live")
    assert row["last_assistant"] == "changed"
    assert row["turn_count"] == 2


def test_row_cache_returns_copies_not_aliases(tmp_path: Path) -> None:
    _seed_session(tmp_path, "alias", "hello")
    first = next(r for r in data_sessions.list_sessions(tmp_path) if r["id"] == "alias")
    first["kind"] = "mutated"
    second = next(r for r in data_sessions.list_sessions(tmp_path) if r["id"] == "alias")
    assert second["kind"] == "chat"


def _seed_large_empty_session(home: Path, sid: str = "bigempty") -> Path:
    p = home / "sessions" / f"{sid}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    filler = "x" * (2 * 1024 * 1024 + 32)
    p.write_text(
        '{"id":"%s","started_at":1714000000.0,"filler":"%s","turns":[]}' % (sid, filler),
        encoding="utf-8",
    )
    return p


def test_large_empty_session_is_never_resumable(tmp_path: Path) -> None:
    _seed_large_empty_session(tmp_path)
    best = data_sessions.latest_chat_summary(tmp_path)
    assert best is None
    row = next(r for r in data_sessions.list_sessions(tmp_path) if r["id"] == "bigempty")
    assert row["kind"] == "empty"
    best_again = data_sessions.latest_chat_summary(tmp_path)
    assert best_again is None


def _seed_multi_turn(home: Path, sid: str = "multi3") -> Path:
    p = home / "sessions" / f"{sid}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({
        "id": sid,
        "started_at": 1.0,
        "turns": [
            {"at": 1.0, "user": "one", "assistant": "a1"},
            {"at": 2.0, "user": "two", "assistant": "a2"},
            {"at": 3.0, "user": "three", "assistant": "a3"},
        ],
    }), encoding="utf-8")
    return p


async def _read_rpc(home: Path, monkeypatch, params: dict) -> dict:
    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda p: home)
    resp = await srv._dispatch({
        "id": "r", "method": "host.session.read",
        "params": {"profile": "default", **params},
    })
    return resp["result"]


@pytest.mark.asyncio
async def test_session_read_full_carries_total_turns_marker(
    tmp_path: Path, monkeypatch,
) -> None:
    _seed_multi_turn(tmp_path)
    result = await _read_rpc(tmp_path, monkeypatch, {"id": "multi3"})
    assert result["total_turns"] == 3
    assert result["turns_offset"] == 0
    assert [t["user"] for t in result["session"]["turns"]] == ["one", "two", "three"]


@pytest.mark.asyncio
async def test_session_read_in_flight_false_when_no_active_engine(
    tmp_path: Path, monkeypatch,
) -> None:
    _seed_multi_turn(tmp_path)
    result = await _read_rpc(tmp_path, monkeypatch, {"id": "multi3"})
    assert result["in_flight"] is False


@pytest.mark.asyncio
async def test_session_read_in_flight_true_while_a_turn_is_running(
    tmp_path: Path, monkeypatch,
) -> None:
    from alpi.host import chat as host_chat
    _seed_multi_turn(tmp_path)
    monkeypatch.setitem(host_chat._session_active, host_chat.session_key("default", "multi3"), object())
    result = await _read_rpc(tmp_path, monkeypatch, {"id": "multi3"})
    assert result["in_flight"] is True


@pytest.mark.asyncio
async def test_session_read_in_flight_ignores_same_session_id_on_another_profile(
    tmp_path: Path, monkeypatch,
) -> None:
    from alpi.host import chat as host_chat
    _seed_multi_turn(tmp_path)
    # A different profile's turn happens to share this session id — must not leak here.
    monkeypatch.setitem(host_chat._session_active, host_chat.session_key("other-profile", "multi3"), object())
    result = await _read_rpc(tmp_path, monkeypatch, {"id": "multi3"})
    assert result["in_flight"] is False


@pytest.mark.asyncio
async def test_session_read_after_turn_returns_only_new_turns(
    tmp_path: Path, monkeypatch,
) -> None:
    _seed_multi_turn(tmp_path)
    result = await _read_rpc(tmp_path, monkeypatch, {"id": "multi3", "after_turn": 1})
    assert result["total_turns"] == 3
    assert result["turns_offset"] == 1
    assert [t["user"] for t in result["session"]["turns"]] == ["two", "three"]
    assert all("unfinished" in t for t in result["session"]["turns"])


@pytest.mark.asyncio
async def test_session_read_after_turn_beyond_total_returns_empty(
    tmp_path: Path, monkeypatch,
) -> None:
    _seed_multi_turn(tmp_path)
    result = await _read_rpc(tmp_path, monkeypatch, {"id": "multi3", "after_turn": 99})
    assert result["total_turns"] == 3
    assert result["turns_offset"] == 3
    assert result["session"]["turns"] == []


@pytest.mark.asyncio
async def test_session_read_tail_turns_returns_last_n(
    tmp_path: Path, monkeypatch,
) -> None:
    _seed_multi_turn(tmp_path)
    result = await _read_rpc(tmp_path, monkeypatch, {"id": "multi3", "tail_turns": 1})
    assert result["total_turns"] == 3
    assert result["turns_offset"] == 2
    assert [t["user"] for t in result["session"]["turns"]] == ["three"]


@pytest.mark.asyncio
async def test_session_read_before_turn_with_max_turns_slices_older_chunk(
    tmp_path: Path, monkeypatch,
) -> None:
    _seed_multi_turn(tmp_path)
    result = await _read_rpc(
        tmp_path, monkeypatch, {"id": "multi3", "before_turn": 2, "max_turns": 1},
    )
    assert result["total_turns"] == 3
    assert result["turns_offset"] == 1
    assert [t["user"] for t in result["session"]["turns"]] == ["two"]


@pytest.mark.asyncio
async def test_session_read_before_turn_without_max_turns_returns_prefix(
    tmp_path: Path, monkeypatch,
) -> None:
    _seed_multi_turn(tmp_path)
    result = await _read_rpc(tmp_path, monkeypatch, {"id": "multi3", "before_turn": 2})
    assert result["turns_offset"] == 0
    assert [t["user"] for t in result["session"]["turns"]] == ["one", "two"]


@pytest.mark.asyncio
async def test_session_read_before_turn_beyond_total_clamps(
    tmp_path: Path, monkeypatch,
) -> None:
    _seed_multi_turn(tmp_path)
    result = await _read_rpc(
        tmp_path, monkeypatch, {"id": "multi3", "before_turn": 99, "max_turns": 2},
    )
    assert result["turns_offset"] == 1
    assert [t["user"] for t in result["session"]["turns"]] == ["two", "three"]


@pytest.mark.asyncio
async def test_session_read_after_turn_wins_over_before_turn(
    tmp_path: Path, monkeypatch,
) -> None:
    _seed_multi_turn(tmp_path)
    result = await _read_rpc(
        tmp_path, monkeypatch,
        {"id": "multi3", "after_turn": 2, "before_turn": 1, "max_turns": 1},
    )
    assert result["turns_offset"] == 2
    assert [t["user"] for t in result["session"]["turns"]] == ["three"]


@pytest.mark.asyncio
async def test_session_read_kind_classifies_pre_slice_first_turn(
    tmp_path: Path, monkeypatch,
) -> None:
    sid = "wgtail"
    p = tmp_path / "sessions" / f"{sid}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({
        "id": sid,
        "started_at": 1.0,
        "turns": [
            {"at": 1.0, "user": "[workgroup-poller] tick", "assistant": "a1"},
            {"at": 2.0, "user": "plain follow-up", "assistant": "a2"},
        ],
    }), encoding="utf-8")
    result = await _read_rpc(tmp_path, monkeypatch, {"id": sid, "tail_turns": 1})
    assert result["kind"] == "workgroup"
    assert [t["user"] for t in result["session"]["turns"]] == ["plain follow-up"]


@pytest.mark.parametrize(
    "marker",
    [
        "[workgroup-pipeline]",
        "[workgroup-gate-final]",
        "[workgroup-watchdog]",
    ],
)
def test_classify_first_user_recognizes_internal_workgroup_markers(marker: str) -> None:
    assert data_sessions.classify_first_user(f"{marker} continue") == "workgroup"


@pytest.mark.asyncio
async def test_session_read_kind_chat_for_plain_sessions(
    tmp_path: Path, monkeypatch,
) -> None:
    _seed_multi_turn(tmp_path)
    result = await _read_rpc(tmp_path, monkeypatch, {"id": "multi3"})
    assert result["kind"] == "chat"


@pytest.mark.asyncio
async def test_session_read_runs_off_the_event_loop(
    tmp_path: Path, monkeypatch,
) -> None:
    import asyncio as _asyncio
    _seed_multi_turn(tmp_path)
    seen: list[str] = []
    real = _asyncio.to_thread

    async def spy(fn, *args, **kwargs):
        seen.append(getattr(fn, "__name__", ""))
        return await real(fn, *args, **kwargs)

    monkeypatch.setattr(data_handlers.asyncio, "to_thread", spy)
    result = await _read_rpc(tmp_path, monkeypatch, {"id": "multi3"})
    assert result["total_turns"] == 3
    assert "_load" in seen


def test_delete_session_archives_spend_before_removing(tmp_path: Path) -> None:
    from alpi import ledger

    _seed_session(tmp_path, "sid1", "hello", connection_id="conn-1")
    assert data_sessions.delete_session(tmp_path, "sid1") is True

    assert not (tmp_path / "sessions" / "sid1.json").exists()
    archive = ledger.read_archive(tmp_path)
    rec = next(r for r in archive if r["kind"] == "session" and r["id"] == "sid1")
    assert rec["cost_usd"] == 0.001
    assert rec["tokens_in"] == 10 and rec["tokens_out"] == 20
    assert rec["connection_id"] == "conn-1"
    assert rec["source_at"] == 1714000000.0


def test_delete_session_archive_survives_a_second_delete(tmp_path: Path) -> None:
    from alpi import ledger

    _seed_session(tmp_path, "sidA", "one")
    data_sessions.delete_session(tmp_path, "sidA")
    _seed_session(tmp_path, "sidB", "two")
    data_sessions.delete_session(tmp_path, "sidB")

    ids = [r["id"] for r in ledger.read_archive(tmp_path) if r["kind"] == "session"]
    assert ids == ["sidA", "sidB"]


def test_delete_session_aborts_when_spend_archive_fails(
    tmp_path: Path, monkeypatch,
) -> None:
    from alpi import ledger

    main = _seed_session(tmp_path, "sid-fail", "hello")

    def fail_archive(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(ledger, "archive_entity", fail_archive)
    assert data_sessions.delete_session(tmp_path, "sid-fail") is False
    assert main.exists()


def test_delete_session_retry_does_not_duplicate_spend(
    tmp_path: Path, monkeypatch,
) -> None:
    from alpi import ledger

    main = _seed_session(tmp_path, "sid-retry", "hello")
    real_unlink = Path.unlink
    fail_main = True

    def unlink_once(path: Path, *args, **kwargs):
        nonlocal fail_main
        if path == main and fail_main:
            fail_main = False
            raise OSError("busy")
        return real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", unlink_once)
    assert data_sessions.delete_session(tmp_path, "sid-retry") is False
    assert data_sessions.delete_session(tmp_path, "sid-retry") is True
    rows = [
        row for row in ledger.read_archive(tmp_path)
        if row["kind"] == "session" and row["id"] == "sid-retry"
    ]
    assert len(rows) == 1


def test_a_session_file_that_is_not_an_object_does_not_fail_the_listing(tmp_path) -> None:
    from alpi.host import sessions as host_sessions

    d = tmp_path / "sessions"
    d.mkdir()
    (d / "odd.json").write_text("[]")
    (d / "fine.json").write_text('{"started_at": 1.0, "turns": []}')

    rows = {r["id"]: r for r in host_sessions.list_sessions(tmp_path)}

    # One bad file used to raise AttributeError out of the whole listing.
    assert set(rows) == {"odd", "fine"}
    assert rows["odd"]["kind"] == "empty" and rows["odd"]["turn_count"] == 0


@pytest.mark.asyncio
async def test_sessions_delete_rpc_lets_a_member_delete_only_its_own_sessions(
    tmp_path: Path, monkeypatch,
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    _seed_session(home, "mine", "hi", connection_id="conn_phone")
    _seed_session(home, "theirs", "hi", connection_id="conn_laptop")
    _seed_session(home, "local", "hi")
    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda p: home)
    monkeypatch.setattr(
        host_server, "_check_token_meta",
        lambda _body: host_server.AuthMeta(True, "member", [], "conn_phone", "dev_phone"),
    )
    sent: list[dict] = []

    async def send(p):
        sent.append(p)

    body = {
        "id": "r", "method": "host.sessions.delete",
        "params": {"auth_token": "t", "profile": "default", "ids": ["mine", "theirs", "local"]},
    }
    await srv._handle_request(json.dumps(body), send, require_token=True)

    assert "host.sessions.delete" not in host_server._ADMIN_METHODS
    assert sent[-1]["result"] == {
        "deleted": ["mine"],
        "errors": [
            {"id": "theirs", "code": "not-found"},
            {"id": "local", "code": "not-found"},
        ],
    }
    assert not (home / "sessions" / "mine.json").exists()
    assert (home / "sessions" / "theirs.json").exists()
    assert (home / "sessions" / "local.json").exists()

    from alpi.host import admin_audit
    rows = [
        json.loads(line)
        for line in admin_audit.audit_path(home).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert [(r["method"], r["role"], r["connection_id"], r["result"]) for r in rows] == [
        ("host.sessions.delete", "member", "conn_phone", "success"),
    ]


@pytest.mark.asyncio
async def test_sessions_delete_rpc_answers_not_found_for_a_busy_foreign_session(
    tmp_path: Path, monkeypatch,
) -> None:
    from alpi.host import chat as host_chat

    home = tmp_path / "home"
    home.mkdir()
    _seed_session(home, "theirs", "hi", connection_id="conn_laptop")
    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda p: home)
    monkeypatch.setattr(
        host_server, "_check_token_meta",
        lambda _body: host_server.AuthMeta(True, "member", [], "conn_phone", "dev_phone"),
    )
    monkeypatch.setitem(host_chat._session_active, host_chat.session_key("default", "theirs"), object())
    sent: list[dict] = []

    async def send(p):
        sent.append(p)

    body = {
        "id": "r", "method": "host.sessions.delete",
        "params": {"auth_token": "t", "profile": "default", "ids": ["theirs"]},
    }
    await srv._handle_request(json.dumps(body), send, require_token=True)

    assert sent[-1]["result"] == {"deleted": [], "errors": [{"id": "theirs", "code": "not-found"}]}
    assert (home / "sessions" / "theirs.json").exists()


@pytest.mark.asyncio
async def test_sessions_delete_rpc_refuses_a_turn_that_starts_during_the_owner_read(
    tmp_path: Path, monkeypatch,
) -> None:
    from alpi.host import chat as host_chat

    home = tmp_path / "home"
    home.mkdir()
    _seed_session(home, "racing", "hi")
    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda p: home)
    real_owner = data_sessions.session_owner

    def owner_read_while_a_turn_starts(home_: Path, sid: str) -> tuple[str, str]:
        owner = real_owner(home_, sid)
        monkeypatch.setitem(host_chat._session_active, host_chat.session_key("default", sid), object())
        return owner

    monkeypatch.setattr(data_sessions, "session_owner", owner_read_while_a_turn_starts)

    response = await srv._dispatch({
        "id": "r", "method": "host.sessions.delete",
        "params": {"profile": "default", "ids": ["racing"]},
    })

    assert response["result"] == {"deleted": [], "errors": [{"id": "racing", "code": "session-busy"}]}
    assert (home / "sessions" / "racing.json").exists()


@pytest.mark.asyncio
async def test_sessions_delete_rpc_holds_the_session_slot_while_deleting_and_releases_it(
    tmp_path: Path, monkeypatch,
) -> None:
    from alpi.host import chat as host_chat

    home = tmp_path / "home"
    home.mkdir()
    _seed_session(home, "held", "hi")
    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda p: home)
    key = host_chat.session_key("default", "held")
    real_delete = data_sessions.delete_session
    seen: dict[str, bool] = {}

    def delete_and_record_claim(home_: Path, sid: str) -> bool:
        seen["claimed"] = key in host_chat._session_active
        return real_delete(home_, sid)

    monkeypatch.setattr(data_sessions, "delete_session", delete_and_record_claim)

    response = await srv._dispatch({
        "id": "r", "method": "host.sessions.delete",
        "params": {"profile": "default", "ids": ["held"]},
    })

    assert response["result"] == {"deleted": ["held"], "errors": []}
    assert seen == {"claimed": True}
    assert key not in host_chat._session_active
    assert not (home / "sessions" / "held.json").exists()


def test_claim_idle_session_blocks_a_second_claim_and_releases_only_its_own() -> None:
    from alpi.host import chat as host_chat

    key = host_chat.session_key("p", "s")
    with host_chat.claim_idle_session("p", "s") as first:
        assert first is True
        with host_chat.claim_idle_session("p", "s") as second:
            assert second is False
        assert key in host_chat._session_active
    assert key not in host_chat._session_active


@pytest.mark.asyncio
async def test_sessions_delete_rpc_refuses_a_session_with_an_open_run_journal(
    tmp_path: Path, monkeypatch,
) -> None:
    from alpi import runs
    from alpi.core.run_context import RunContext

    home = tmp_path / "home"
    home.mkdir()
    _seed_session(home, "external", "hi")
    runs.start(RunContext("r-ext", home, home, "default", "user", "external", "host"))
    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda p: home)

    response = await srv._dispatch({
        "id": "r", "method": "host.sessions.delete",
        "params": {"profile": "default", "ids": ["external"]},
    })

    assert response["result"] == {"deleted": [], "errors": [{"id": "external", "code": "session-busy"}]}
    assert (home / "sessions" / "external.json").exists()


@pytest.mark.asyncio
async def test_sessions_delete_rpc_fails_closed_when_run_journals_cannot_be_verified(
    tmp_path: Path, monkeypatch,
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    _seed_session(home, "kept", "hi")
    (home / "runs").write_text("not a directory", encoding="utf-8")
    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda p: home)

    response = await srv._dispatch({
        "id": "r", "method": "host.sessions.delete",
        "params": {"profile": "default", "ids": ["kept"]},
    })

    assert response["result"] == {"deleted": [], "errors": [{"id": "kept", "code": "cannot-verify"}]}
    assert (home / "sessions" / "kept.json").exists()


@pytest.mark.asyncio
async def test_sessions_delete_rpc_keeps_the_claim_until_the_worker_finishes_after_a_cancel(
    tmp_path: Path, monkeypatch,
) -> None:
    import asyncio
    import threading

    from alpi.host import chat as host_chat

    home = tmp_path / "home"
    home.mkdir()
    _seed_session(home, "slow", "hi")
    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    monkeypatch.setattr(data_handlers, "_resolve_home", lambda p: home)
    key = host_chat.session_key("default", "slow")
    entered = threading.Event()
    release = threading.Event()
    real_delete = data_sessions.delete_session

    def delete_once_released(home_: Path, sid: str) -> bool:
        entered.set()
        assert release.wait(5)
        return real_delete(home_, sid)

    monkeypatch.setattr(data_sessions, "delete_session", delete_once_released)

    task = asyncio.ensure_future(srv._dispatch({
        "id": "r", "method": "host.sessions.delete",
        "params": {"profile": "default", "ids": ["slow"]},
    }))
    assert await asyncio.to_thread(entered.wait, 5)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass

    assert key in host_chat._session_active
    assert (home / "sessions" / "slow.json").exists()

    release.set()
    for _ in range(250):
        if key not in host_chat._session_active:
            break
        await asyncio.sleep(0.02)
    assert key not in host_chat._session_active
    assert not (home / "sessions" / "slow.json").exists()


def test_session_save_persists_the_device_id_beside_the_connection(tmp_path: Path) -> None:
    from alpi.session import Session, Turn

    session = Session(tmp_path, "m", connection_id="conn", device_id="dev_a")
    session.turns.append(Turn(1, "hi", [], "ok"))
    text = session.save().read_text(encoding="utf-8")

    assert text.index('"connection_id"') < text.index('"device_id"') < text.index('"turns"')
    assert data_sessions.session_owner(tmp_path, session.id) == ("conn", "dev_a")
    assert data_sessions.list_sessions(tmp_path)[0]["device_id"] == "dev_a"


def test_session_owner_of_a_legacy_session_is_host_without_device(tmp_path: Path) -> None:
    _seed_session(tmp_path, "legacy", "hi")
    assert data_sessions.session_owner(tmp_path, "legacy") == ("host", "")
    assert data_sessions.session_connection_id(tmp_path, "legacy") == "host"


def test_large_session_header_exposes_the_device_id(tmp_path: Path) -> None:
    p = tmp_path / "sessions" / "big.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({
        "id": "big", "model": "m", "connection_id": "conn", "device_id": "dev_a",
        "started_at": 1.0,
        "turns": [{"at": 1.0, "user": "x" * (data_sessions._LARGE_SESSION_BYTES + 1), "assistant": "ok"}],
    }), encoding="utf-8")

    row = data_sessions.list_sessions(tmp_path)[0]

    assert row["turn_count"] == 0
    assert (row["connection_id"], row["device_id"]) == ("conn", "dev_a")


def test_a_streaming_sidecar_never_makes_a_listing_parse_the_session_again(tmp_path: Path, monkeypatch) -> None:
    _seed_session(tmp_path, "live", "hello there")
    _seed_session(tmp_path, "idle", "another chat")
    first = {r["id"]: r for r in data_sessions.list_sessions(tmp_path)}
    index = tmp_path / "sessions" / "_index.json"
    stamp = index.stat().st_mtime_ns

    parsed: list[str] = []
    real = data_sessions._compute_row
    monkeypatch.setattr(data_sessions, "_compute_row", lambda p, stats: (parsed.append(p.stem), real(p, stats))[1])
    sidecar = tmp_path / "sessions" / "_events_live.jsonl"
    for frames in (5, 50):
        sidecar.write_text('{"seq": 1}\n' * frames, encoding="utf-8")
        rows = {r["id"]: r for r in data_sessions.list_sessions(tmp_path)}
        latest, count = data_sessions.session_overview(tmp_path)
        assert rows["live"]["size_bytes"] == first["live"]["size_bytes"] + sidecar.stat().st_size
        assert rows["idle"] == first["idle"]
        assert count == 2 and latest is not None
    assert parsed == []
    assert index.stat().st_mtime_ns == stamp

    data_sessions._clear_row_cache()
    assert {r["id"] for r in data_sessions.list_sessions(tmp_path)} == {"live", "idle"}
    assert parsed == []


def test_one_overview_pass_gives_the_latest_chat_and_the_count_the_two_calls_gave(tmp_path: Path, monkeypatch) -> None:
    _seed_session(tmp_path, "old", "first chat", started_at=1714000000.0)
    _seed_session(tmp_path, "new", "second chat", started_at=1714000900.0)
    _seed_session(tmp_path, "wg", "[workgroup] task", started_at=1714001800.0)
    scans: list[Path] = []
    real = data_sessions._scan_sessions
    monkeypatch.setattr(data_sessions, "_scan_sessions", lambda d: (scans.append(d), real(d))[1])
    latest, count = data_sessions.session_overview(tmp_path)
    assert len(scans) == 1
    assert latest["id"] == "new" and count == 3
    assert data_sessions.latest_chat_summary(tmp_path)["id"] == "new"
    assert data_sessions.count_sessions(tmp_path) == 3
    only_old = lambda row: row["id"] == "old"  # noqa: E731
    assert data_sessions.session_overview(tmp_path, can_read=only_old) == (data_sessions.latest_chat_summary(tmp_path, can_read=only_old), 1)
    assert data_sessions.session_overview(tmp_path / "missing") == (None, 0)


def test_a_listing_never_probes_for_a_sidecar_the_directory_does_not_hold(tmp_path: Path, monkeypatch) -> None:
    for i in range(6):
        _seed_session(tmp_path, f"s{i}", f"chat {i}")
    (tmp_path / "sessions" / "_events_s3.jsonl").write_text("{}\n", encoding="utf-8")
    (tmp_path / "sessions" / ".s9.tmp").write_text("{}", encoding="utf-8")
    (tmp_path / "sessions" / "notes.txt").write_text("x", encoding="utf-8")
    data_sessions.list_sessions(tmp_path)

    probed: list[str] = []
    real = os.stat

    def counting(path, *a, **k):
        probed.append(os.fspath(path))
        return real(path, *a, **k)

    monkeypatch.setattr(os, "stat", counting)
    monkeypatch.setattr(Path, "stat", lambda self, **k: counting(self, **k))
    rows = data_sessions.list_sessions(tmp_path)
    assert len(rows) == 6
    assert [p for p in probed if "_events_" in p and not p.endswith("_events_s3.jsonl")] == []


def test_a_large_session_still_takes_its_recency_from_the_sidecar(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(data_sessions, "_LARGE_SESSION_BYTES", 64)
    _seed_session(tmp_path, "big", "x" * 400, started_at=1714000000.0)
    before = data_sessions.list_sessions(tmp_path)[0]["updated_at"]
    sidecar = tmp_path / "sessions" / "_events_big.jsonl"
    sidecar.write_text("{}\n", encoding="utf-8")
    later = int(before) + 5000
    os.utime(sidecar, (later, later))
    assert data_sessions.list_sessions(tmp_path)[0]["updated_at"] == float(later)


@pytest.mark.asyncio
@pytest.mark.parametrize("large", [False, True])
@pytest.mark.parametrize("text", ["", "[1,2,3]", "[review] notes"])
async def test_chat_history_handles_attachment_and_bracketed_openers(tmp_path, monkeypatch, text, large):
    from alpi import cli, home

    monkeypatch.setattr(home, "_ROOT", tmp_path)
    old = _seed_session(tmp_path, "older", "old")
    os.utime(old, (10, 10))
    path = _seed_session(tmp_path, "recent", text, started_at=1714000200.0)
    data = json.loads(path.read_text())
    if not text:
        data["turns"][0]["attachments"] = [{"path": "/private/file.pdf"}]
    data["turns"].append({"user": "[SCHEDULED: later]", "assistant": "x" * (2100000 if large else 1)})
    path.write_text(json.dumps(data))
    for _ in range(2):
        row = data_sessions.list_sessions(tmp_path)[0]
        assert row["kind"] == "chat" and row["first_user"] == (text or "Attachment")
        assert data_sessions.latest_chat_summary(tmp_path)["id"] == "recent"
        data_sessions._clear_row_cache()
    result = await data_handlers._session_read({"profile": "default", "id": "recent", "tail_turns": 1}, None)
    assert result["kind"] == "chat" and result["turns_offset"] == 1
    assert json.loads(path.read_text())["turns"][0]["user"] == text
    monkeypatch.setattr(cli, "_hydrate_from_path", lambda engine, p, console: p == path)
    assert cli._continue_last_session(None, tmp_path)


@pytest.mark.parametrize("sid, text", [
    ("job-nightly", "run"), ("follow", "[SCHEDULED FOLLOW-UP: answer]"),
    ("dispatch", "[workgroup] task"), ("blank", ""),
])
def test_internal_and_empty_records_are_not_resumed(tmp_path, sid, text):
    from alpi import cli

    path = _seed_session(tmp_path, sid, text)
    assert not cli._is_local_chat_session_path(path)
    assert data_sessions.latest_chat_summary(tmp_path) is None


def test_large_attachment_after_tool_output_still_appears_in_history(tmp_path):
    path = _seed_session(tmp_path, "upload", "")
    data = json.loads(path.read_text())
    first = data["turns"][0]
    first["tools"] = [{"result": "x" * 2100000, "args": {"attachments": [{}]}}]
    data["turns"].append({"user": "", "attachments": [{}]})
    for attached in (False, True):
        if attached:
            first["attachments"] = [{"path": "/private/file"}]
        path.write_text(json.dumps(data))
        row = data_sessions.list_sessions(tmp_path)[0]
        assert row["kind"] == ("chat" if attached else "empty")

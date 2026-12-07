import argparse
import asyncio
import json
import os
import random
import subprocess
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

CHILD_FLAG = "ALPI_MEMORY_MEASURE_CHILD"
TEMP_PREFIX = "alpi-mem-"
REPO = Path(__file__).resolve().parents[1]
ASSISTANT_TEXT = ("The deployment finished and the three checks passed; the cache warmed in 41 seconds. " * 14).strip()
USER_TEXT = "Check yesterday's deploy and tell me whether the cache warm-up is still slow."


def _session(sid: str, turns: int, started: float, big: bool) -> dict:
    body = ASSISTANT_TEXT * (40 if big else 1)
    return {
        "id": sid,
        "model": "openrouter/deepseek/deepseek-v4.1-flash",
        "started_at": started,
        "input_tokens": 1200 * turns,
        "output_tokens": 300 * turns,
        "cost_usd": 0.002 * turns,
        "connection_id": "host",
        "last_ctx_tokens": 9000,
        "turns": [
            {
                "at": started + i * 60,
                "user": USER_TEXT,
                "assistant": body,
                "tools": [{"name": "terminal", "args": {"command": "tail -n 50 deploy.log"}, "ok": True, "output": body[:600]}],
            }
            for i in range(turns)
        ],
    }


def _seed(root: Path, profiles: int, sessions: int, turns: int, big_every: int) -> list[tuple[str, str]]:
    from alpi import config as cfg_mod

    names = ["default"] + [f"p{i}" for i in range(1, profiles)]
    homes = {"default": root}
    for name in names[1:]:
        homes[name] = root / "profiles" / name
    rng = random.Random(7)
    picked: list[tuple[str, str]] = []
    for name, home in homes.items():
        home.mkdir(parents=True, exist_ok=True)
        cfg_mod.save(cfg_mod.Config(home=home, model="openrouter/deepseek/deepseek-v4.1-flash"))
    now = time.time()
    for n in range(sessions):
        name = names[n % len(names)]
        sid = f"s{n:06d}"
        folder = homes[name] / "sessions"
        folder.mkdir(exist_ok=True)
        big = big_every > 0 and n % big_every == 0
        payload = _session(sid, turns, now - rng.randint(0, 90 * 86400), big)
        (folder / f"{sid}.json").write_text(json.dumps(payload), encoding="utf-8")
        picked.append((name, sid))
    return picked


def _rss_kb() -> int:
    statm = Path("/proc/self/statm")
    if statm.exists():
        return int(statm.read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE") // 1024
    out = subprocess.run(["ps", "-o", "rss=", "-p", str(os.getpid())], capture_output=True, text=True)
    return int(out.stdout.strip() or 0)


def _own_temp_home() -> Path:
    home = Path(os.environ.get("HOME", "")).resolve()
    root = Path(os.environ.get("ALPI_HOME", "")).resolve()
    temp = Path(tempfile.gettempdir()).resolve()
    if not (home.name.startswith(TEMP_PREFIX) and home.parent == temp and root == home / ".alpi"):
        raise SystemExit(f"refusing to seed {root}: not a {TEMP_PREFIX}* home this script created under {temp}")
    if any(root.iterdir()):
        raise SystemExit(f"refusing to seed {root}: it is not empty")
    return root


def _json_bytes(value) -> int:
    return len(json.dumps(value, default=str))


async def _load(server, picked: list[tuple[str, str]], rounds: int, reads: int) -> None:
    profiles = sorted({name for name, _ in picked})
    rng = random.Random(11)
    for _ in range(rounds):
        await server._dispatch({"id": "s", "method": "host.profile.summaries", "params": {}})
        for name in profiles:
            await server._dispatch({"id": "l", "method": "host.sessions.list", "params": {"profile": name}})
    for i in range(reads):
        name, sid = rng.choice(picked)
        await server._dispatch({"id": f"r{i}", "method": "host.session.read", "params": {"profile": name, "id": sid}})


def _child(args: argparse.Namespace) -> dict:
    _own_temp_home()
    sys.path.insert(0, str(REPO))
    rss_bare = _rss_kb()
    import alpi.engine  # noqa: F401
    rss_imports = _rss_kb()
    tracemalloc.start(1)
    root = _own_temp_home()
    started = time.monotonic()
    picked = _seed(root, args.profiles, args.sessions, args.turns, args.big_every)
    seeded_s = time.monotonic() - started

    from alpi.host import device_state, handlers
    from alpi.host import server as host_server
    from alpi.host import sessions as data_sessions

    server = host_server.Server(home=root)
    handlers.register(server)
    device_state.register(server)
    before = tracemalloc.take_snapshot()
    rss_before = _rss_kb()
    traced_before = tracemalloc.get_traced_memory()[0]
    asyncio.run(_load(server, picked, args.rounds, args.reads))
    after = tracemalloc.take_snapshot()
    traced_after, traced_peak = tracemalloc.get_traced_memory()
    rss_after = _rss_kb()

    holders = [
        {"where": str(stat.traceback[0]), "kib": round(stat.size_diff / 1024, 1), "blocks": stat.count_diff}
        for stat in after.compare_to(before, "lineno")[: args.top]
    ]
    with data_sessions._row_cache_lock:
        rows = list(data_sessions._row_cache.values())
    payloads = list(data_sessions._payload_cache.values())
    return {
        "shape": {
            "profiles": args.profiles, "sessions": args.sessions, "turns": args.turns,
            "big_every": args.big_every, "rounds": args.rounds, "reads": args.reads,
            "disk_mib": round(sum(p.stat().st_size for p in root.rglob("*.json")) / 2**20, 1),
            "seed_s": round(seeded_s, 1),
        },
        "rss_kib": {"bare": rss_bare, "after_imports": rss_imports, "before_load": rss_before, "after_load": rss_after},
        "traced_kib": {
            "before_load": round(traced_before / 1024), "after_load": round(traced_after / 1024),
            "peak": round(traced_peak / 1024),
        },
        "caches": {
            "row_cache": {"entries": len(rows), "max": data_sessions._ROW_CACHE_MAX, "json_kib": round(sum(_json_bytes(r[1]) for r in rows) / 1024)},
            "payload_cache": {"entries": len(payloads), "max": data_sessions._PAYLOAD_CACHE_MAX, "json_kib": round(sum(_json_bytes(p[1]) for p in payloads) / 1024)},
            "summary_cache": {"entries": len(device_state._summary_cache)},
        },
        "top_holders": holders,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="measure_daemon_memory")
    parser.add_argument("--profiles", type=int, default=9)
    parser.add_argument("--sessions", type=int, default=7400)
    parser.add_argument("--turns", type=int, default=6)
    parser.add_argument("--big-every", type=int, default=400)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--reads", type=int, default=300)
    parser.add_argument("--top", type=int, default=15)
    args = parser.parse_args(argv)
    if os.environ.get(CHILD_FLAG) == "1":
        print(json.dumps(_child(args), indent=2))
        return 0
    with tempfile.TemporaryDirectory(prefix=TEMP_PREFIX) as tmp:
        env = {k: v for k, v in os.environ.items() if not k.startswith("ALPI_")}
        env |= {"HOME": tmp, "ALPI_HOME": str(Path(tmp) / ".alpi"), CHILD_FLAG: "1"}
        (Path(tmp) / ".alpi").mkdir()
        return subprocess.run([sys.executable, __file__, *(argv if argv is not None else sys.argv[1:])], env=env).returncode


if __name__ == "__main__":
    sys.exit(main())

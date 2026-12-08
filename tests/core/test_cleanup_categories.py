"""``setup → Cleanup`` lists per-sender @-mention threads alongside
sessions/logs/etc. so the user can wipe a remitente's memory from
the menu instead of `rm`-ing files."""

from __future__ import annotations

from pathlib import Path

import pytest

from alpi import home as home_mod
from alpi.alp import mention_thread
from alpi.cli import _cleanup_categories


def test_mentions_category_lists_thread_files(tmp_path: Path) -> None:
    mention_thread.append(tmp_path, "alice", "u", "a")
    mention_thread.append(tmp_path, "carol", "u", "a")

    cats = _cleanup_categories(tmp_path)
    mentions = next(c for c in cats if c["key"] == "mentions")

    names = sorted(p.name for p in mentions["files"])
    assert names == ["alice.json", "carol.json"]
    assert mentions["size"] > 0


def test_attachments_category_only_offers_expired_staging(tmp_path: Path) -> None:
    import os
    import time

    from alpi.host.attachments_rpc import _STAGE_TTL_SECONDS

    tmp = tmp_path / "host" / "attachments" / "tmp"
    tmp.mkdir(parents=True)
    fresh = tmp / "fresh"
    fresh.mkdir()
    (fresh / "scan.pdf").write_bytes(b"%PDF still consumable")
    expired = tmp / "expired"
    expired.mkdir()
    (expired / "old.pdf").write_bytes(b"%PDF stale")
    old = time.time() - _STAGE_TTL_SECONDS - 60
    os.utime(expired, (old, old))

    cats = _cleanup_categories(tmp_path)
    att = next(c for c in cats if c["key"] == "attachments")

    assert [p.name for p in att["files"]] == ["expired"]
    assert att["size"] > 0
    assert att["action"] == "rmtree"


def test_knowledge_category_absent_when_store_has_no_freelist(tmp_path: Path) -> None:
    """No `knowledge.sqlite` and no freelist -> cleanup row appears with
    size 0, empty files, and the vacuum action. Empty list makes the
    cleanup loop skip it just like other empty categories."""
    cats = _cleanup_categories(tmp_path)
    knowledge = next(c for c in cats if c["key"] == "knowledge")
    assert knowledge["size"] == 0
    assert knowledge["files"] == []
    assert knowledge["action"] == "vacuum"


def test_knowledge_category_surfaces_freelist_bytes(tmp_path: Path) -> None:
    """After artificial bloat the knowledge category must surface reclaimable
    bytes and point at `knowledge.sqlite` for display."""
    import sqlite3

    from alpi.core import store as store_mod

    sp = store_mod.store_path(tmp_path)
    sp.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(sp)
    try:
        conn.execute("CREATE TABLE bloat(id INTEGER PRIMARY KEY, blob BLOB)")
        conn.executemany(
            "INSERT INTO bloat(blob) VALUES (?)",
            [(b"\x00" * 4096,) for _ in range(200)],
        )
        conn.commit()
        conn.execute("DROP TABLE bloat")
        conn.commit()
    finally:
        conn.close()

    cats = _cleanup_categories(tmp_path)
    knowledge = next(c for c in cats if c["key"] == "knowledge")
    assert knowledge["size"] > 0
    assert knowledge["files"] == [sp]
    assert knowledge["action"] == "vacuum"


def test_compact_reclaims_freelist_without_deleting_store(tmp_path: Path) -> None:
    """`compact()` runs VACUUM and shrinks the file but must NOT unlink
    `knowledge.sqlite` - embeddings would be lost."""
    import sqlite3

    from alpi.core import store as store_mod

    sp = store_mod.store_path(tmp_path)
    sp.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(sp)
    try:
        conn.execute("CREATE TABLE keep(id INTEGER PRIMARY KEY, blob BLOB)")
        conn.execute("INSERT INTO keep(blob) VALUES (?)", (b"survivor",))
        conn.execute("CREATE TABLE bloat(id INTEGER PRIMARY KEY, blob BLOB)")
        conn.executemany(
            "INSERT INTO bloat(blob) VALUES (?)",
            [(b"\x00" * 4096,) for _ in range(200)],
        )
        conn.commit()
        conn.execute("DROP TABLE bloat")
        conn.commit()
    finally:
        conn.close()

    before, after = store_mod.compact(tmp_path)
    assert before > after
    assert sp.exists()
    assert store_mod.reclaimable_bytes(tmp_path) == 0
    conn = sqlite3.connect(sp)
    try:
        row = conn.execute("SELECT blob FROM keep").fetchone()
    finally:
        conn.close()
    assert row[0] == b"survivor"


def test_compact_returns_zero_when_no_store(tmp_path: Path) -> None:
    from alpi.core import store as store_mod
    assert store_mod.compact(tmp_path) == (0, 0)
    assert store_mod.reclaimable_bytes(tmp_path) == 0


def test_curator_category_lists_report_dirs_recursively(tmp_path: Path) -> None:
    """Curator writes ``logs/curator/<ts>/report.md`` + ``.json``. The Cleanup category must surface the per-run dirs (not flat files) and report total bytes from rglob."""
    from alpi import curator
    for ts in (1_700_000_000.0, 1_800_000_000.0):
        curator.write_report(tmp_path, curator.review(tmp_path, now=ts), ts=ts)

    cats = _cleanup_categories(tmp_path)
    cur = next(c for c in cats if c["key"] == "curator")

    assert cur["action"] == "rmtree"
    assert len(cur["files"]) == 2
    assert all(p.is_dir() for p in cur["files"])
    assert cur["size"] > 0
    for d in cur["files"]:
        assert (d / "report.md").exists()
        assert (d / "report.json").exists()


def test_curator_category_empty_when_no_reports(tmp_path: Path) -> None:
    cats = _cleanup_categories(tmp_path)
    cur = next(c for c in cats if c["key"] == "curator")
    assert cur["files"] == []
    assert cur["size"] == 0
    assert cur["action"] == "rmtree"


def test_bootstrap_gitignore_covers_private_dirs(tmp_path: Path) -> None:
    """A profile's ``.gitignore`` must hide every dir that holds private
    history so users syncing ``~/.alpi`` via git don't leak chats."""
    home_mod.ensure_home(tmp_path)
    gi = (tmp_path / ".gitignore").read_text()
    for needle in ("sessions/", "mentions/", "runs/", "secrets/"):
        assert needle in gi, f"missing {needle!r} in .gitignore"


def test_bootstrap_adds_new_private_entries_to_existing_gitignore(tmp_path: Path) -> None:
    (tmp_path / ".gitignore").write_text("custom.local\n")

    home_mod.ensure_home(tmp_path)

    entries = (tmp_path / ".gitignore").read_text().splitlines()
    assert "custom.local" in entries
    assert "runs/" in entries
    assert ".config.lock" in entries


def test_bootstrap_does_not_follow_gitignore_symlink(tmp_path: Path) -> None:
    outside = tmp_path / "outside-ignore"
    outside.write_text("leave-me\n")
    home = tmp_path / "home"
    home.mkdir()
    (home / ".gitignore").symlink_to(outside)

    home_mod.ensure_home(home)

    assert outside.read_text() == "leave-me\n"


def test_bootstrap_does_not_chmod_private_directory_symlink(tmp_path: Path) -> None:
    import os

    outside = tmp_path / "outside-runs"
    outside.mkdir(mode=0o755)
    home = tmp_path / "home"
    home.mkdir()
    (home / "runs").symlink_to(outside)

    home_mod.ensure_home(home)

    assert os.stat(outside).st_mode & 0o777 == 0o755


def test_runs_cleanup_only_offers_old_inactive_journals(tmp_path: Path) -> None:
    import os
    import time

    from alpi import cleanup, runs
    from alpi.core.run_context import RunContext

    old = RunContext("old", tmp_path, tmp_path, "default", "user", "s", "host")
    active = RunContext("active", tmp_path, tmp_path, "default", "user", "s", "host")
    hung = RunContext("hung", tmp_path, tmp_path, "default", "user", "s", "host")
    fresh = RunContext("fresh", tmp_path, tmp_path, "default", "user", "s", "host")
    for context in (old, active, hung, fresh):
        runs.start(context)
    runs.finish(old, "completed")
    runs.finish(active, "completed")
    runs.finish(fresh, "completed")
    (tmp_path / "runs" / "corrupt.jsonl").write_text("not a journal\n")
    stale = time.time() - (cleanup.RUNS_KEEP_DAYS + 5) * 86_400
    for name in ("old", "active", "hung", "corrupt"):
        os.utime(tmp_path / "runs" / f"{name}.jsonl", (stale, stale))
    runs.register_active(active, object())
    try:
        cat = next(c for c in cleanup.categories(tmp_path) if c["key"] == "runs")
        assert [path.name for path in cat["files"]] == ["old.jsonl"]
        result = cleanup.apply(tmp_path, "runs")
    finally:
        runs.unregister_active(active)

    assert result["ok"] and result["removed"] == 1
    assert not runs.run_path(tmp_path, old.run_id).exists()
    for name in ("active", "hung", "fresh", "corrupt"):
        assert (tmp_path / "runs" / f"{name}.jsonl").exists(), name


def test_runs_cleanup_fails_closed_when_active_state_is_unknown(
    tmp_path: Path, monkeypatch,
) -> None:
    import os
    import time

    from alpi import cleanup, runs
    from alpi.core.run_context import RunContext

    context = RunContext("old", tmp_path, tmp_path, "default", "user", "s", "host")
    runs.start(context)
    stale = time.time() - (cleanup.RUNS_KEEP_DAYS + 5) * 86_400
    os.utime(runs.run_path(tmp_path, context.run_id), (stale, stale))

    def fail_profile_name(_home):
        raise RuntimeError("profile state unavailable")

    monkeypatch.setattr("alpi.home.profile_name", fail_profile_name)

    cat = next(c for c in cleanup.categories(tmp_path) if c["key"] == "runs")

    assert cat["files"] == []


def test_runs_cleanup_does_not_follow_runs_symlink(tmp_path: Path) -> None:
    import os
    import time

    from alpi import cleanup

    outside = tmp_path / "outside-runs"
    outside.mkdir()
    journal = outside / "run.jsonl"
    journal.write_text("private")
    stale = time.time() - (cleanup.RUNS_KEEP_DAYS + 5) * 86_400
    os.utime(journal, (stale, stale))
    home = tmp_path / "home"
    home.mkdir()
    (home / "runs").symlink_to(outside)

    cat = next(c for c in cleanup.categories(home) if c["key"] == "runs")

    assert cat["files"] == []
    assert journal.exists()


def test_generated_category_lists_only_old_out_files(tmp_path: Path) -> None:
    import os
    import time

    from alpi import cleanup

    out = tmp_path / "out"
    (out / "nested").mkdir(parents=True)
    old = out / "old-image.jpg"
    old.write_text("jpg")
    stale = time.time() - (cleanup.GENERATED_KEEP_DAYS + 5) * 86_400
    os.utime(old, (stale, stale))
    old_nested = out / "nested" / "old-doc.pdf"
    old_nested.write_text("pdf")
    os.utime(old_nested, (stale, stale))
    fresh = out / "fresh.png"
    fresh.write_text("png")

    cat = next(c for c in cleanup.categories(tmp_path) if c["key"] == "generated")
    assert cat["destructive"] is True
    assert sorted(p.name for p in cat["files"]) == ["old-doc.pdf", "old-image.jpg"]

    result = cleanup.apply(tmp_path, "generated")
    assert result["ok"] and result["removed"] == 2
    assert fresh.exists() and not old.exists() and not old_nested.exists()


def test_bootstrap_gitignore_covers_out_and_run_state(tmp_path: Path) -> None:
    home_mod.ensure_home(tmp_path)
    gi = (tmp_path / ".gitignore").read_text()
    for needle in ("out/", "schedule/runs.json"):
        assert needle in gi, f"missing {needle!r} in .gitignore"


def test_generated_refuses_symlinked_out_root(tmp_path: Path) -> None:
    import os
    import time

    from alpi import cleanup

    outside = tmp_path / "outside"
    outside.mkdir()
    victim = outside / "victim.pdf"
    victim.write_text("precious")
    stale = time.time() - (cleanup.GENERATED_KEEP_DAYS + 5) * 86_400
    os.utime(victim, (stale, stale))
    home = tmp_path / "home"
    home.mkdir()
    (home / "out").symlink_to(outside)

    cat = next(c for c in cleanup.categories(home) if c["key"] == "generated")
    assert cat["files"] == []
    cleanup.apply(home, "generated")
    assert victim.exists()


def test_generated_skips_symlinks_inside_out(tmp_path: Path) -> None:
    import os
    import time

    from alpi import cleanup

    outside = tmp_path / "outside"
    (outside / "deep").mkdir(parents=True)
    victim = outside / "deep" / "victim.pdf"
    victim.write_text("precious")
    loose = outside / "loose.pdf"
    loose.write_text("precious")
    home = tmp_path / "home"
    (home / "out").mkdir(parents=True)
    (home / "out" / "link-dir").symlink_to(outside / "deep")
    (home / "out" / "link-file.pdf").symlink_to(loose)
    stale = time.time() - (cleanup.GENERATED_KEEP_DAYS + 5) * 86_400
    for p in (victim, loose, home / "out" / "link-file.pdf"):
        try:
            os.utime(p, (stale, stale), follow_symlinks=False)
        except (NotImplementedError, OSError):
            os.utime(p, (stale, stale))

    cat = next(c for c in cleanup.categories(home) if c["key"] == "generated")
    assert cat["files"] == []
    cleanup.apply(home, "generated")
    assert victim.exists() and loose.exists()


def test_ensure_home_provisions_private_out_dir(tmp_path: Path) -> None:
    import stat

    home_mod.ensure_home(tmp_path)
    out = tmp_path / "out"
    assert out.is_dir()
    assert stat.S_IMODE(out.stat().st_mode) == 0o700
    assert home_mod.out_root(tmp_path) == out


def test_ensure_home_never_touches_a_symlinked_out(tmp_path: Path) -> None:
    import stat

    outside = tmp_path / "outside"
    outside.mkdir(mode=0o755)
    home = tmp_path / "home"
    home.mkdir()
    (home / "out").symlink_to(outside)
    home_mod.ensure_home(home)
    assert stat.S_IMODE(outside.stat().st_mode) == 0o755
    assert home_mod.out_root(home) is None


def test_ensure_home_survives_broken_out_symlink(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "out").symlink_to(tmp_path / "gone")
    home_mod.ensure_home(home)
    assert (home / "out").is_symlink()
    assert home_mod.out_root(home) is None


def test_ensure_home_leaves_regular_file_named_out(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "out").write_text("i am a file")
    home_mod.ensure_home(home)
    assert (home / "out").read_text() == "i am a file"
    assert home_mod.out_root(home) is None


def test_plan_tags_each_key_with_its_group(tmp_path: Path) -> None:
    from alpi.cleanup import GROUP_OF, plan

    for row in plan(tmp_path):
        assert row["group"] == GROUP_OF[row["key"]]




def test_cleaning_workgroups_archives_each_group_spend_first(tmp_path: Path) -> None:
    import json as _json

    from alpi import cleanup as cleanup_mod
    from alpi import ledger

    wg = tmp_path / "alp" / "workgroups" / "proj-x"
    wg.mkdir(parents=True)
    (wg / "transcript.jsonl").write_text(
        _json.dumps({"seq": 1, "cost": {"usd": 0.25, "tokens_in": 100, "tokens_out": 40}}) + "\n"
        + _json.dumps({"seq": 2, "cost": {"usd": 0.75, "tokens_in": 200, "tokens_out": 60}}) + "\n",
    )

    result = cleanup_mod.apply(tmp_path, "workgroups")
    assert result["ok"]
    assert not (wg / "transcript.jsonl").exists()

    rec = next(r for r in ledger.read_archive(tmp_path) if r["kind"] == "workgroup" and r["id"] == "proj-x")
    assert rec["cost_usd"] == 1.0
    assert rec["tokens_in"] == 300 and rec["tokens_out"] == 100


def test_cleaning_workgroups_aborts_when_spend_archive_fails(
    tmp_path: Path, monkeypatch,
) -> None:
    from alpi import cleanup as cleanup_mod
    from alpi import ledger

    transcript = tmp_path / "alp" / "workgroups" / "proj-x" / "transcript.jsonl"
    transcript.parent.mkdir(parents=True)
    transcript.write_text('{"seq":1,"cost":{"usd":0.25}}\n')

    def fail_archive(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(ledger, "archive_entity", fail_archive)
    result = cleanup_mod.apply(tmp_path, "workgroups")
    assert result["ok"] is False
    assert result["removed"] == 0
    assert transcript.exists()


def test_tombstones_category_offers_only_expired_markers_and_apply_unlinks_them(
    tmp_path: Path,
) -> None:
    import os
    import time

    from alpi.alp import subscription as sub_mod
    from alpi.cleanup import apply, plan
    from alpi.cli import _cleanup_status

    d = sub_mod._tombstones_dir(tmp_path)
    d.mkdir(parents=True)
    (d / "wg_fresh").touch()
    (d / "wg_old").touch()
    old = time.time() - (sub_mod.TOMBSTONES_KEEP_DAYS + 1) * 86_400
    os.utime(d / "wg_old", (old, old))

    cats = _cleanup_categories(tmp_path)
    tomb = next(c for c in cats if c["key"] == "tombstones")
    assert [p.name for p in tomb["files"]] == ["wg_old"]
    assert tomb["size"] == 0
    row = next(c for c in plan(tmp_path) if c["key"] == "tombstones")
    assert (row["count"], row["group"], row["destructive"]) == (1, "caches", False)
    assert _cleanup_status(tmp_path) == "1 item reclaimable"

    result = apply(tmp_path, "tombstones")
    assert (result["ok"], result["removed"]) == (True, 1)
    assert sorted(p.name for p in d.iterdir()) == ["wg_fresh"]
    assert _cleanup_status(tmp_path) == "nothing to clean"


def test_cleanup_survives_an_undecodable_subscriptions_file(tmp_path: Path) -> None:
    import os
    import time

    from alpi.alp import subscription as sub_mod

    d = sub_mod._tombstones_dir(tmp_path)
    d.mkdir(parents=True)
    (d / "wg_old").touch()
    old = time.time() - (sub_mod.TOMBSTONES_KEEP_DAYS + 1) * 86_400
    os.utime(d / "wg_old", (old, old))
    sub_mod.path(tmp_path).write_bytes(b"\xff\xfe\x00")

    tomb = next(c for c in _cleanup_categories(tmp_path) if c["key"] == "tombstones")
    assert tomb["files"] == []


def test_cleanup_status_counts_items_next_to_bytes(tmp_path: Path) -> None:
    import os
    import time

    from alpi.alp import subscription as sub_mod
    from alpi.cli import _cleanup_status

    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "agent.log").write_bytes(b"x" * 300_000)
    d = sub_mod._tombstones_dir(tmp_path)
    d.mkdir(parents=True)
    (d / "wg_old").touch()
    old = time.time() - (sub_mod.TOMBSTONES_KEEP_DAYS + 1) * 86_400
    os.utime(d / "wg_old", (old, old))

    assert _cleanup_status(tmp_path) == f"{home_mod.format_bytes(300_000)} · 2 items reclaimable"


def test_runs_cleanup_size_cap_selects_the_oldest_completed_journals(
    tmp_path: Path, monkeypatch,
) -> None:
    import os
    import time

    from alpi import cleanup, runs
    from alpi.core.run_context import RunContext

    sizes: dict[str, int] = {}
    now = time.time()
    for i, name in enumerate(("oldest", "middle", "newest", "running")):
        context = RunContext(name, tmp_path, tmp_path, "default", "user", "s", "host")
        runs.start(context)
        runs.append(tmp_path, name, "agent.tool_end", {"output": "x" * (400 - 100 * i)})
        if name != "running":
            runs.finish(context, "completed")
        path = runs.run_path(tmp_path, name)
        stamp = now - 3600 * (5 - i)
        os.utime(path, (stamp, stamp))
        sizes[name] = path.stat().st_size

    monkeypatch.setattr(cleanup, "RUNS_KEEP_BYTES", sizes["middle"] + sizes["newest"])
    cat = next(c for c in cleanup.categories(tmp_path) if c["key"] == "runs")
    assert [p.name for p in cat["files"]] == ["oldest.jsonl"]

    monkeypatch.setattr(cleanup, "RUNS_KEEP_BYTES", sizes["newest"])
    cat = next(c for c in cleanup.categories(tmp_path) if c["key"] == "runs")
    assert [p.name for p in cat["files"]] == ["oldest.jsonl", "middle.jsonl"]

    monkeypatch.setattr(cleanup, "RUNS_KEEP_BYTES", 0)
    cat = next(c for c in cleanup.categories(tmp_path) if c["key"] == "runs")
    assert [p.name for p in cat["files"]] == ["oldest.jsonl", "middle.jsonl", "newest.jsonl"]
    assert runs.run_path(tmp_path, "running").exists()


def test_runs_cleanup_size_cap_spares_journals_still_settling(tmp_path: Path, monkeypatch) -> None:
    import os
    import time

    from alpi import cleanup, runs
    from alpi.core.run_context import RunContext

    for name in ("settling", "ancient"):
        context = RunContext(name, tmp_path, tmp_path, "default", "user", "s", "host")
        runs.start(context)
        runs.append(tmp_path, name, "agent.usage", {"cost": 0.31, "tokens_in": 900})
        runs.finish(context, "completed")
    ancient = time.time() - (cleanup.RUNS_KEEP_DAYS + 1) * 86_400
    os.utime(runs.run_path(tmp_path, "ancient"), (ancient, ancient))

    monkeypatch.setattr(cleanup, "RUNS_KEEP_BYTES", 0)
    cat = next(c for c in cleanup.categories(tmp_path) if c["key"] == "runs")
    assert [p.name for p in cat["files"]] == ["ancient.jsonl"]
    assert cat["label"] == "Old and excess run journals"

    settled = time.time() - cleanup.RUNS_SETTLE_SECONDS - 1
    os.utime(runs.run_path(tmp_path, "settling"), (settled, settled))
    cat = next(c for c in cleanup.categories(tmp_path) if c["key"] == "runs")
    assert sorted(p.name for p in cat["files"]) == ["ancient.jsonl", "settling.jsonl"]


def test_cleaning_workgroups_drops_dirs_and_tombstones_every_profile(
    tmp_path: Path, monkeypatch,
) -> None:
    from alpi import cleanup as cleanup_mod
    from alpi import home as home_mod
    from alpi.alp import subscription as sub_mod

    root = tmp_path / ".alpi"
    hub = root / "profiles" / "mira"
    member = root / "profiles" / "lingua"
    for p in (hub, member, root):
        (p / "alp").mkdir(parents=True)
    monkeypatch.setattr(home_mod, "_ROOT", root)

    wg = hub / "alp" / "workgroups" / "wg_abcdefghijklmnop"
    wg.mkdir(parents=True)
    (wg / "transcript.jsonl").write_text('{"seq":1,"cost":{"usd":0.1}}\n')
    (wg / "gates").mkdir()

    result = cleanup_mod.apply(hub, "workgroups")

    assert result["ok"], result
    assert not wg.exists()
    for p in (hub, member, root):
        assert "wg_abcdefghijklmnop" in sub_mod.tombstones(p)


def test_cleaning_workgroups_preserves_group_created_after_archive(tmp_path, monkeypatch):
    from alpi import cleanup, home, ledger
    from alpi.alp import subscription

    monkeypatch.setattr(home, "_ROOT", tmp_path)
    old = tmp_path / "alp/workgroups/old"
    new = old.parent / "new"
    old.mkdir(parents=True)
    transcript = old / "transcript.jsonl"
    transcript.write_text('{"seq":1,"cost":{"usd":1}}\n')
    size = transcript.stat().st_size
    archive = cleanup.archive_workgroup_spend

    def archive_then_create(h, group):
        error = archive(h, group)
        new.mkdir()
        (new / "transcript.jsonl").write_text('{"seq":1,"cost":{"usd":99}}\n')
        return error

    monkeypatch.setattr(cleanup, "archive_workgroup_spend", archive_then_create)
    result = cleanup.apply(tmp_path, "workgroups")

    assert result == {
        "key": "workgroups", "ok": True, "removed": 1,
        "freed_bytes": size, "errors": [],
    }
    assert not old.exists()
    assert (new / "transcript.jsonl").exists()
    assert "new" not in subscription.tombstones(tmp_path)
    archived = ledger.read_archive(tmp_path)
    assert [(r["id"], r["cost_usd"]) for r in archived] == [("old", 1.0)]


def test_cleaning_workgroups_reports_removal_failure_without_purging(tmp_path, monkeypatch):
    from alpi import cleanup, home
    from alpi.alp import subscription, workgroup

    monkeypatch.setattr(home, "_ROOT", tmp_path)
    group = tmp_path / "alp/workgroups/stuck"
    group.mkdir(parents=True)
    transcript = group / "transcript.jsonl"
    transcript.write_text('{"seq":1,"cost":{"usd":1}}\n')
    turns = tmp_path / "alp/turns.jsonl"
    turns.write_text("{}\n")
    purged = []

    def fail_remove(path, **kwargs):
        if not kwargs.get("ignore_errors"):
            raise PermissionError("directory is not writable")

    monkeypatch.setattr(workgroup._shutil, "rmtree", fail_remove)
    monkeypatch.setattr(workgroup, "_purge_after_delete", lambda *args: purged.append(args))
    result = cleanup.apply(tmp_path, "workgroups")

    assert result["ok"] is False
    assert result["removed"] == result["freed_bytes"] == 0
    assert "directory is not writable" in result["errors"][0]
    assert transcript.exists()
    assert turns.exists()
    assert "stuck" not in subscription.tombstones(tmp_path)
    assert purged == []


def _wg_with_spend(root: Path, declared: dict, settlements: list) -> Path:
    import json
    wg = root / "alp" / "workgroups" / "wg_abcdefghijklmnop"
    wg.mkdir(parents=True)
    (wg / "transcript.jsonl").write_text(
        json.dumps({"seq": 1, "ts": "2026-05-01T00:00:01Z", "cost": declared}) + "\n",
    )
    if settlements is not None:
        (wg / "ledger.json").write_text(json.dumps({"settlements": settlements}))
    return wg


def test_archived_spend_includes_the_residual_a_member_never_declared(tmp_path, monkeypatch):
    from alpi import cleanup, ledger

    _wg_with_spend(
        tmp_path,
        {"usd": 0.10, "tokens_in": 100, "tokens_out": 10},
        [{"ts": "2026-05-01T01:00:00Z", "from": "PK", "turn_id": "t1",
          "cost": {"usd": 0.70, "tokens_in": 700, "tokens_out": 70}}],
    )

    assert cleanup.archive_workgroup_spend(
        tmp_path, tmp_path / "alp" / "workgroups" / "wg_abcdefghijklmnop",
    ) is None
    row = ledger.read_archive(tmp_path)[-1]
    assert row["cost_usd"] == 0.80
    assert row["tokens_in"] == 800
    assert row["tokens_out"] == 80


def test_a_workgroup_whose_only_spend_is_a_residual_still_reaches_the_archive(
    tmp_path, monkeypatch,
):
    from alpi import cleanup, ledger

    _wg_with_spend(
        tmp_path, {},
        [{"ts": "2026-05-01T01:00:00Z", "from": "PK", "turn_id": "t1",
          "cost": {"usd": 0.42, "tokens_in": 400, "tokens_out": 20}}],
    )

    cleanup.archive_workgroup_spend(
        tmp_path, tmp_path / "alp" / "workgroups" / "wg_abcdefghijklmnop",
    )
    rows = ledger.read_archive(tmp_path)
    assert len(rows) == 1 and rows[0]["cost_usd"] == 0.42


@pytest.mark.parametrize("raw", ["{ not json", "null", "[]", '"a string"'])
def test_a_ledger_it_cannot_read_refuses_to_archive_rather_than_undercount(tmp_path, raw):
    from alpi import cleanup, ledger

    wg = _wg_with_spend(tmp_path, {"usd": 0.10}, None)
    (wg / "ledger.json").write_text(raw)

    err = cleanup.archive_workgroup_spend(tmp_path, wg)
    assert err and "ledger" in err.lower()
    assert ledger.read_archive(tmp_path) == []


@pytest.mark.parametrize("settlements", [
    {"t1": {"cost": {"usd": 5}}},
    [42],
    "none",
    [{"turn_id": "t1", "cost": "free"}],
    [{"turn_id": "t1", "cost": []}],
    [{"turn_id": "t1", "cost": 0}],
    [{"turn_id": "t1", "cost": False}],
    [{"turn_id": "t1", "cost": ""}],
    [{"turn_id": "t1", "cost": None}],
    [{"turn_id": "t1"}],
])
def test_a_ledger_shaped_wrong_refuses_rather_than_reading_it_as_no_spend(tmp_path, settlements):
    import json
    from alpi import cleanup, ledger

    wg = _wg_with_spend(tmp_path, {"usd": 0.10}, None)
    (wg / "ledger.json").write_text(json.dumps({"settlements": settlements}))

    err = cleanup.archive_workgroup_spend(tmp_path, wg)
    assert err and "ledger" in err.lower()
    assert ledger.read_archive(tmp_path) == []


def test_a_residual_with_no_output_tokens_is_not_counted_as_its_total(tmp_path):
    from alpi import cleanup, ledger

    _wg_with_spend(
        tmp_path, {},
        [{"ts": "2026-05-01T01:00:00Z", "from": "PK", "turn_id": "t1",
          "cost": {"usd": 0.5, "tokens": 100, "tokens_in": 100, "tokens_out": 0}}],
    )

    cleanup.archive_workgroup_spend(
        tmp_path, tmp_path / "alp" / "workgroups" / "wg_abcdefghijklmnop",
    )
    row = ledger.read_archive(tmp_path)[-1]
    assert (row["tokens_in"], row["tokens_out"]) == (100, 0)


def test_a_post_carrying_only_a_total_still_falls_back_to_it(tmp_path):
    from alpi import cleanup, ledger

    _wg_with_spend(tmp_path, {"usd": 0.2, "tokens": 90}, [])

    cleanup.archive_workgroup_spend(
        tmp_path, tmp_path / "alp" / "workgroups" / "wg_abcdefghijklmnop",
    )
    row = ledger.read_archive(tmp_path)[-1]
    assert row["tokens_out"] == 90

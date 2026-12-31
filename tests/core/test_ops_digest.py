"""OPS.1 — evidence digest aggregator.

Verifies each section reads existing primitives without mutating disk,
window parsing, and end-to-end shape stability for downstream consumers
(JSON output, CLI render, future cli automation)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from alpi import memory, ops_digest, promotion, skills_usage
from alpi.memory import MemoryStore


# ---------- parse_window ----------


@pytest.mark.parametrize("value, expected", [
    ("7d", 7.0),
    ("30d", 30.0),
    ("12h", 0.5),
    ("24h", 1.0),
    ("60m", 60 / 1440.0),
    ("3", 3.0),
    ("0.5", 0.5),
    (7, 7.0),
    (1.5, 1.5),
])
def test_parse_window_accepts_shorthand_and_numeric(value, expected) -> None:
    assert ops_digest.parse_window(value) == pytest.approx(expected)


@pytest.mark.parametrize("value", [
    "", "abc", "7x", "-3d", "0d", "0", -5, 0,
])
def test_parse_window_rejects_invalid(value) -> None:
    with pytest.raises(ValueError):
        ops_digest.parse_window(value)


# ---------- bootstrap fixture ----------


@pytest.fixture
def home(tmp_path: Path) -> Path:
    (tmp_path / "memories").mkdir(parents=True, exist_ok=True)
    MemoryStore(home=tmp_path).seed_defaults()
    return tmp_path


# ---------- tools section ----------


def test_tools_section_counts_unavailable_via_availability_report(
    home: Path, monkeypatch,
) -> None:
    """OPS.1 doesn't enumerate tools itself — it consumes the TL.1
    availability_report so adding a new optional-dep tool elsewhere lands
    in the digest for free."""
    from alpi import tools as tools_mod
    monkeypatch.setattr(
        tools_mod, "availability_report",
        lambda: [
            ("read_file", True, ""),
            ("browser", False, "playwright not installed"),
            ("memory", True, ""),
            ("stt", False, "no speech engine for linux riscv64"),
        ],
    )
    report = ops_digest.run_digest(home, now=1_700_000_000.0)
    assert report.tools.total == 4
    assert ("browser", "playwright not installed") in report.tools.unavailable
    assert ("stt", "no speech engine for linux riscv64") in report.tools.unavailable
    assert len(report.tools.unavailable) == 2


# ---------- skills section ----------


def test_skills_section_reuses_telemetry_summary(home: Path) -> None:
    now = 1_700_000_000.0
    day = 86400.0
    skills_usage.record_usage(home, "fresh-skill", "run", now=now - 1 * day)
    skills_usage.record_usage(home, "ageing", "view", now=now - 45 * day)
    skills_usage.record_usage(home, "cold-pin", "view",
                              pinned=True, now=now - 100 * day)

    report = ops_digest.run_digest(home, now=now)
    sk = report.skills
    assert sk.total == 3
    assert sk.by_state["active"] == 1
    assert sk.by_state["stale"] == 1
    assert sk.by_state["archived"] == 1
    assert ("cold-pin", "archived") in sk.pinned_cold
    assert sk.top_used[0][0] == "fresh-skill"


# ---------- memory section ----------


def test_memory_section_pending_queue_oldest_and_targets(home: Path) -> None:
    now = 1_700_000_000.0
    path = promotion.queue_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        {"id": "a", "created_at": now - 3 * 86400.0,
         "source": "compaction", "session_id": "s1",
         "model": "m", "target": "USER.md",
         "text": "fact 1", "confidence": "normal", "warnings": []},
        {"id": "b", "created_at": now - 1 * 86400.0,
         "source": "manual", "session_id": "s2",
         "model": "m", "target": "MEMORY.md",
         "text": "fact 2", "confidence": "normal", "warnings": []},
    ]
    path.write_text("\n".join(json.dumps(r) for r in rows))

    report = ops_digest.run_digest(home, now=now)
    mem = report.memory
    assert mem.promotion_pending == 2
    assert mem.promotion_oldest_age_days == pytest.approx(3.0, abs=0.01)
    assert mem.promotion_by_target == {"USER.md": 1, "MEMORY.md": 1}


def test_memory_section_drops_expired_pending(home: Path) -> None:
    """Promotion rows older than ``promotion.MAX_AGE_DAYS`` would be pruned
    on the next write; OPS.1 reads them as already-gone so the count
    matches what the operator would see post-cleanup."""
    now = 1_700_000_000.0
    path = promotion.queue_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "id": "old", "created_at": now - 60 * 86400.0,
        "source": "compaction", "session_id": "s",
        "model": "m", "target": "USER.md",
        "text": "expired", "confidence": "normal", "warnings": [],
    }
    path.write_text(json.dumps(row) + "\n")

    report = ops_digest.run_digest(home, now=now)
    assert report.memory.promotion_pending == 0


def test_memory_section_does_not_rewrite_queue(home: Path) -> None:
    """Trip-wire: the digest must not touch ``promotion_queue.jsonl`` even
    when it observes expired rows. Read-only is a hard guarantee of OPS.1
    so it can be run from cron without surprising mutations."""
    now = 1_700_000_000.0
    path = promotion.queue_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    original = json.dumps({
        "id": "old", "created_at": now - 60 * 86400.0,
        "source": "compaction", "session_id": "s",
        "model": "m", "target": "USER.md",
        "text": "expired", "confidence": "normal", "warnings": [],
    }) + "\n"
    path.write_text(original)

    ops_digest.run_digest(home, now=now)
    assert path.read_text() == original


def test_memory_section_flags_usage_pressure(home: Path) -> None:
    """A USER.md or MEMORY.md at ≥80% of cap is one of the few signals
    worth surfacing in the digest. CM.1 lite (no audit run, just file
    size against cap)."""
    big = "x" * int(memory.USER_CHAR_LIMIT * 0.85)
    (home / "memories" / "USER.md").write_text(big)
    report = ops_digest.run_digest(home, now=1_700_000_000.0)
    assert any("USER.md" in w and "%" in w for w in report.memory.pressure_warnings)


# ---------- compaction section ----------


def test_compaction_section_filters_by_window(home: Path) -> None:
    """Window respects ``--since`` so a 7d invocation drops a 30d-old
    event but keeps a 1d-old one. Same JSONL format as CM.1's audit."""
    now = 1_700_000_000.0
    day = 86400.0
    log = home / "logs" / "compaction.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        {"ts": now - 1 * day, "tokens_before": 4000, "tokens_after": 1000, "fired": True},
        {"ts": now - 3 * day, "tokens_before": 2000, "tokens_after": 800, "fired": True},
        {"ts": now - 30 * day, "tokens_before": 1000, "tokens_after": 500, "fired": False},
    ]
    log.write_text("\n".join(json.dumps(r) for r in rows))

    report = ops_digest.run_digest(home, window_days=7.0, now=now)
    c = report.compaction
    assert c.events_in_window == 2
    assert c.fired_pct == pytest.approx(1.0, abs=0.01)
    assert c.avg_ratio == pytest.approx((0.25 + 0.4) / 2, abs=0.01)


def test_compaction_section_handles_missing_log(home: Path) -> None:
    report = ops_digest.run_digest(home)
    assert report.compaction.events_in_window == 0
    assert report.compaction.avg_ratio is None


def test_compaction_section_tolerates_malformed_rows(home: Path) -> None:
    """A corrupt row must not abort the rest of the window — observability
    that crashes on bad data is worse than no observability."""
    now = 1_700_000_000.0
    log = home / "logs" / "compaction.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        json.dumps({"ts": now - 86400.0, "tokens_before": 2000,
                    "tokens_after": 800, "fired": True}),
        "{not valid json",
        "true",  # not a dict
        json.dumps({"ts": "not-a-number"}),
    ]
    log.write_text("\n".join(lines))

    report = ops_digest.run_digest(home, window_days=7.0, now=now)
    assert report.compaction.events_in_window == 1
    assert report.compaction.fired_pct == 1.0


# ---------- end-to-end ----------


def test_run_digest_returns_complete_report_shape(home: Path) -> None:
    """Smoke test: every section populates without raising on a fresh
    profile. Shape stability matters because the CLI's JSON output is the
    contract for any future automation that consumes the digest."""
    report = ops_digest.run_digest(home, window_days=7.0, now=1_700_000_000.0)
    assert isinstance(report.window_days, float)
    assert report.window_days == 7.0
    assert isinstance(report.tools, ops_digest.ToolsSection)
    assert isinstance(report.skills, ops_digest.SkillsSection)
    assert isinstance(report.memory, ops_digest.MemorySection)
    assert isinstance(report.compaction, ops_digest.CompactionSection)
    assert isinstance(report.runs, ops_digest.RunsSection)


def test_run_digest_is_read_only(home: Path) -> None:
    """Trip-wire mirroring ``memory audit``'s read-only test — the digest
    must never write to any directory under the profile root."""
    (home / "memories" / "USER.md").write_text("hello\n")
    (home / "memories" / "MEMORY.md").write_text("world\n")
    skills_usage.record_usage(home, "x", "view")
    snapshot = {
        p: p.read_bytes()
        for p in home.rglob("*")
        if p.is_file()
    }
    ops_digest.run_digest(home, window_days=7.0)
    after = {
        p: p.read_bytes()
        for p in home.rglob("*")
        if p.is_file()
    }
    assert snapshot == after


# ---------- runs section ----------


def test_runs_section_empty_without_ledger(home: Path) -> None:
    report = ops_digest.run_digest(home, now=1_700_000_000.0)
    assert report.runs.total == 0
    assert report.runs.recent_failures == []
    assert report.runs.slowest == []


def test_runs_section_aggregates_ledger(home: Path) -> None:
    from alpi import run_ledger
    run_ledger.record(home, kind="agent", outcome="ok", elapsed_s=1.0, at=1.0)
    run_ledger.record(home, kind="schedule", outcome="timeout", elapsed_s=600.0,
                      at=2.0, timeout_reason="timeout_600s")
    run_ledger.record(home, kind="terminal", outcome="error", elapsed_s=40.0, at=3.0)
    report = ops_digest.run_digest(home, now=1_700_000_000.0)
    runs = report.runs
    assert runs.total == 3
    assert runs.by_kind == {"agent": 1, "schedule": 1, "terminal": 1}
    assert {f["outcome"] for f in runs.recent_failures} == {"timeout", "error"}
    # Slowest first.
    assert runs.slowest[0]["kind"] == "schedule"


def test_runs_section_tolerates_corrupt_ledger(home: Path) -> None:
    (home / "logs").mkdir(parents=True, exist_ok=True)
    (home / "logs" / "runs.jsonl").write_text("not json\n{\"kind\":\"agent\",\"outcome\":\"ok\",\"elapsed_s\":1}\n")
    report = ops_digest.run_digest(home, now=1_700_000_000.0)
    assert report.runs.total == 1  # bad line skipped, valid one kept


# ---------- CLI contract ----------


def test_cli_digest_json_emits_stable_schema(tmp_path: Path, monkeypatch) -> None:
    """``alpi digest --json`` is the contract any future automation
    consumes. This pins the top-level schema so a downstream OPS dashboard
    or external script can't be silently broken by a rename."""
    from click.testing import CliRunner
    from alpi import cli

    monkeypatch.setenv("ALPI_HOME", str(tmp_path))
    (tmp_path / "memories").mkdir(parents=True, exist_ok=True)
    MemoryStore(home=tmp_path).seed_defaults()

    result = CliRunner().invoke(cli.main, ["digest", "--json"])
    assert result.exit_code == 0, result.output

    payload = json.loads(result.output)
    assert payload["window_days"] == 7.0
    assert "generated_at" in payload
    for section in ("tools", "skills", "memory", "compaction", "runs", "cache"):
        assert section in payload, f"missing section: {section}"
    assert "unavailable" in payload["tools"]
    assert "promotion_pending" in payload["memory"]
    assert "events_in_window" in payload["compaction"]
    assert "by_kind" in payload["runs"] and "recent_failures" in payload["runs"]
    assert "tokens_measured" in payload["cache"]


def test_cli_digest_human_render_includes_each_section(
    tmp_path: Path, monkeypatch,
) -> None:
    """Smoke for the Rich render. Section headers must all appear so the
    operator's quick scan keeps working as new sections get added/renamed."""
    from click.testing import CliRunner
    from alpi import cli

    monkeypatch.setenv("ALPI_HOME", str(tmp_path))
    (tmp_path / "memories").mkdir(parents=True, exist_ok=True)
    MemoryStore(home=tmp_path).seed_defaults()

    result = CliRunner().invoke(cli.main, ["digest"])
    assert result.exit_code == 0, result.output
    out = result.output
    assert "digest" in out
    assert "window:" in out
    for heading in ("Tools", "Skills", "Memory", "Compaction", "Runs", "Prompt cache"):
        assert heading in out, f"missing section heading: {heading}"


def test_cli_digest_respects_since_flag(tmp_path: Path, monkeypatch) -> None:
    """``alpi digest --since 24h`` lands as window_days=1.0 in the JSON output so
    downstream automation can plumb the window through reliably."""
    from click.testing import CliRunner
    from alpi import cli

    monkeypatch.setenv("ALPI_HOME", str(tmp_path))
    (tmp_path / "memories").mkdir(parents=True, exist_ok=True)
    MemoryStore(home=tmp_path).seed_defaults()

    result = CliRunner().invoke(
        cli.main, ["digest", "--since", "24h", "--json"],
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["window_days"] == pytest.approx(1.0)


def test_cli_digest_rejects_invalid_since(tmp_path: Path, monkeypatch) -> None:
    """A garbage ``--since`` surfaces a clear ClickException with non-zero
    exit, not a silent fallback to the default. Operator scripts can rely
    on the failure being explicit."""
    from click.testing import CliRunner
    from alpi import cli

    monkeypatch.setenv("ALPI_HOME", str(tmp_path))

    result = CliRunner().invoke(cli.main, ["digest", "--since", "wibble"])
    assert result.exit_code != 0
    assert "invalid window" in result.output.lower()


def test_cache_section_reads_the_ledger_window(tmp_path: Path) -> None:
    from alpi import ledger

    ledger.record(tmp_path, usd=0.01, tokens=1000, tokens_in=900, tokens_out=100,
                  tokens_cached=600, cache_discount_usd=0.003, cost_source="provider")
    report = ops_digest.run_digest(tmp_path, window_days=7.0)
    assert report.cache.tokens_cached == 600
    assert report.cache.tokens_measured == 900
    assert report.cache.hit_pct == pytest.approx(100.0 * 600 / 900)
    assert report.cache.cache_discount_usd == pytest.approx(0.003)
    assert report.cache.cost_sources == {"provider": 1}


def test_cache_section_is_empty_without_provider_data(tmp_path: Path) -> None:
    report = ops_digest.run_digest(tmp_path, window_days=7.0)
    assert report.cache.tokens_measured == 0
    assert report.cache.hit_pct is None
    json.loads(json.dumps(__import__("dataclasses").asdict(report), default=str))


def test_prune_passes_are_counted_apart_from_compactions(home: Path) -> None:
    now = 1_700_000_000.0
    log = home / "logs" / "compaction.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        {"ts": now - 3600, "trigger": "auto", "tokens_before": 4000, "tokens_after": 1000, "fired": True},
        {"ts": now - 3600, "trigger": "prune", "tokens_before": 200000, "tokens_after": 150000, "fired": False},
        {"ts": now - 3600, "trigger": "prune", "tokens_before": 180000, "tokens_after": 140000, "fired": False},
    ]
    log.write_text("\n".join(json.dumps(r) for r in rows))

    c = ops_digest.run_digest(home, window_days=7.0, now=now).compaction
    assert (c.events_in_window, c.prunes_in_window) == (1, 2)
    assert c.fired_pct == pytest.approx(1.0)
    assert c.avg_ratio == pytest.approx(0.25)


def test_the_digest_prints_prunes_when_nothing_compacted(home: Path) -> None:
    from rich.console import Console

    from alpi import cli

    now = 1_700_000_000.0
    log = home / "logs" / "compaction.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(json.dumps({"ts": now - 60, "trigger": "prune", "tokens_before": 2, "tokens_after": 1, "fired": False}))
    console = Console(record=True, width=200)
    cli._render_digest(ops_digest.run_digest(home, window_days=7.0, now=now), console)
    out = console.export_text()
    assert "no compactions in last 7.0d" in out and "1 tool-output prune(s)" in out


def test_a_failed_summary_is_not_counted_as_a_compaction(home: Path) -> None:
    now = 1_700_000_000.0
    log = home / "logs" / "compaction.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        {"ts": now - 60, "trigger": "auto", "tokens_before": 4000, "tokens_after": 1000, "fired": True},
        {"ts": now - 30, "trigger": "summary_failed", "tokens_before": 4000, "tokens_after": 4000, "fired": False},
    ]
    log.write_text("\n".join(json.dumps(r) for r in rows))

    c = ops_digest.run_digest(home, window_days=7.0, now=now).compaction

    assert c.events_in_window == 1 and c.fired_pct == pytest.approx(1.0) and c.avg_ratio == pytest.approx(0.25)


def test_a_tool_that_only_lacks_setup_is_not_reported_as_unavailable(home: Path, monkeypatch) -> None:
    from alpi import tools as tools_mod
    monkeypatch.setattr(
        tools_mod, "availability_report",
        lambda: [
            ("email", False, "no email account configured"),
            ("peer", False, "no peer pinned in peers.yaml"),
            ("browser", False, "playwright not installed"),
        ],
    )

    report = ops_digest.run_digest(home, now=1_700_000_000.0)

    assert report.tools.unavailable == [("browser", "playwright not installed")]


def _recorded_run(home: Path, calls: list[tuple[str, bool, str]], *, age_days: float = 0.0, now: float = 1_700_000_000.0) -> Path:
    import os

    from alpi import runs
    from alpi.core.run_context import RunContext
    from alpi.engine import AgentEvent

    context = RunContext.create(
        home=home, workspace=home, profile="default", source="user", session_id="s1", connection_id="host",
    )
    runs.start(context, model="model", input_text="do the thing")
    for index, (name, ok, output, *rest) in enumerate(calls):
        args = rest[0] if rest else {"q": "x"}
        runs.record_agent_event(context, AgentEvent(kind="tool_start", name=name, args={"q": "x"}, tool_id=f"t{index}"))
        runs.record_agent_event(context, AgentEvent(kind="tool_end", name=name, args=args, output=output, ok=ok, tool_id=f"t{index}"))
    runs.finish(context, "completed")
    path = runs.run_path(home, context.run_id)
    stamp = now - age_days * 86400.0
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    path.write_text("".join(json.dumps({**row, "at": stamp}) + "\n" for row in rows))
    os.utime(path, (stamp, stamp))
    return path


def test_the_digest_counts_calls_and_failures_per_tool_from_the_journals(home: Path) -> None:
    now = 1_700_000_000.0
    _recorded_run(home, [
        ("knowledge", True, '{"results": []}'),
        ("knowledge", False, "ERROR: Empty query: only `query` is searched"),
        ("knowledge", False, "ERROR: Empty query: only `query` is searched"),
        ("knowledge", False, "ERROR: k must be in [1, 50]."),
        ("read_file", True, "contents"),
    ], age_days=1, now=now)
    _recorded_run(home, [
        ("read_file", False, "ERROR: not found: /Users/someone/notes-2026-12-04.md\npartial output"),
        ("read_file", False, "ERROR: not found: /tmp/other/file-7.md"),
        ("terminal", True, "ok"),
    ], age_days=2, now=now)
    _recorded_run(home, [("workflow", False, "ERROR: boom")] * 5, age_days=30, now=now)

    section = ops_digest.run_digest(home, window_days=7.0, now=now).tool_calls

    assert (section.calls, section.failed, section.unknown, section.journals, section.journals_skipped) == (8, 5, 0, 2, 0)
    assert section.by_tool == [
        {"name": "knowledge", "calls": 4, "failed": 3, "unknown": 0, "failed_pct": 75.0,
         "top_error": "Empty query: only <…> is searched", "top_error_count": 2},
        {"name": "read_file", "calls": 3, "failed": 2, "unknown": 0, "failed_pct": 66.7,
         "top_error": "not found: <path>", "top_error_count": 2},
        {"name": "terminal", "calls": 1, "failed": 0, "unknown": 0, "failed_pct": 0.0, "top_error": "", "top_error_count": 0},
    ]


def test_a_call_too_large_for_its_record_is_counted_with_an_unknown_outcome(home: Path) -> None:
    from alpi import runs

    now = 1_700_000_000.0
    big = {"path": "a.py", "old_string": "x\"\n" * (runs.MAX_EVENT_BYTES // 4), "new_string": "y\"\n" * (runs.MAX_EVENT_BYTES // 4)}
    path = _recorded_run(home, [("edit_file", True, "ok", big), ("edit_file", False, "ERROR: old_string not found"), ("edit_file", True, "ok")], now=now)
    assert '"truncated": true' in path.read_text()

    section = ops_digest.run_digest(home, now=now).tool_calls

    assert section.by_tool == [{
        "name": "edit_file", "calls": 3, "failed": 1, "unknown": 1, "failed_pct": 50.0,
        "top_error": "old_string not found", "top_error_count": 1,
    }]


def test_a_call_skipped_by_an_interrupt_is_not_a_failure_of_its_tool(home: Path) -> None:
    now = 1_700_000_000.0
    _recorded_run(home, [
        ("terminal", True, "ok"),
        ("terminal", False, "[engine] skipped — user interrupted"),
        ("web_fetch", False, "[engine] skipped — user interrupted"),
        ("search", False, "ERROR: search is exhausted for this turn: its last 3 calls failed the same way"),
        ("search", False, "ERROR: search is exhausted for this turn with these arguments: 5 identical calls failed"),
    ], now=now)

    section = ops_digest.run_digest(home, now=now).tool_calls

    assert [(row["name"], row["calls"], row["failed"]) for row in section.by_tool] == [("terminal", 1, 0)]


def test_a_malformed_journal_never_stops_the_digest_and_old_events_stay_out(home: Path) -> None:
    import os

    now = 1_700_000_000.0
    good = _recorded_run(home, [("search", False, "ERROR: rg exited 2")], now=now)
    for name, lines in {
        "odd.jsonl": ['{"kind": "agent.tool_end", "data": {"name": ["x"], "ok": false}}', '["agent.tool_end"]', "not json agent.tool_end", '{"kind": "agent.tool_end", "data": "x"}'],
        "binary.jsonl": ["\udcff agent.tool_end \x00"],
    }.items():
        (home / "runs" / name).write_bytes("\n".join(lines).encode("utf-8", "surrogateescape"))
        os.utime(home / "runs" / name, (now, now))
    with good.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"seq": 900, "at": now - 30 * 86400, "kind": "agent.tool_end", "data": {"name": "search", "ok": False, "output": "ERROR: ancient"}}) + "\n")
        handle.write(json.dumps({"seq": 901, "at": now + 3600, "kind": "agent.tool_end", "data": {"name": "search", "ok": True, "output": "from the future"}}) + "\n")
    os.utime(good, (now, now))

    section = ops_digest.run_digest(home, now=now).tool_calls

    assert section.by_tool == [{
        "name": "search", "calls": 1, "failed": 1, "unknown": 0, "failed_pct": 100.0,
        "top_error": "rg exited N", "top_error_count": 1,
    }]


def test_the_tool_calls_section_reads_nothing_without_journals(home: Path, tmp_path: Path) -> None:
    assert ops_digest.run_digest(home, now=1_700_000_000.0).tool_calls == ops_digest.ToolCallsSection(calls=0)

    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (home / "runs").symlink_to(elsewhere)
    assert ops_digest.run_digest(home, now=1_700_000_000.0).tool_calls.calls == 0


def test_a_window_with_more_journals_than_the_reader_takes_says_so(home: Path, monkeypatch) -> None:
    now = 1_700_000_000.0
    for day in (1, 2, 3):
        _recorded_run(home, [("search", False, f"ERROR: failed on day {day}")], age_days=day, now=now)
    monkeypatch.setattr(ops_digest, "TOOL_CALL_JOURNALS_MAX", 2)

    section = ops_digest.run_digest(home, now=now).tool_calls

    assert (section.journals, section.journals_skipped, section.calls) == (2, 1, 2)


def test_the_digest_prints_failures_per_tool_and_keeps_them_in_json(home: Path) -> None:
    import io

    from rich.console import Console

    from alpi import cli, runs

    now = 1_700_000_000.0
    _recorded_run(home, [
        ("email", False, "ERROR: [red]no account[/red] 'work'"), ("email", True, "sent"), ("todo", True, "ok"),
        ("edit_file", True, "ok", {"path": "a.py", "old_string": "y\"\n" * (runs.MAX_EVENT_BYTES // 4), "new_string": "z\"\n" * (runs.MAX_EVENT_BYTES // 4)}),
    ], now=now)
    report = ops_digest.run_digest(home, now=now)
    out = io.StringIO()

    cli._render_digest(report, Console(file=out, width=200, color_system=None))

    text = out.getvalue()
    assert "4 calls in 1 run · 1 failed (33.3%) · 1 too large to tell" in text
    assert "email — 1 of 2 failed (50.0%) · most common (1): [red]no account[/red] <…>" in text
    assert "todo —" not in text
    assert json.loads(cli._digest_to_json(report))["tool_calls"]["by_tool"][0]["name"] == "email"


@pytest.mark.parametrize("text, shape", [
    ("", ""),
    ("\n\n  second line is first \n third", "second line is first"),
    ("ERROR: timeout after 120s (pid 48211)\nstdout tail", "timeout after Ns (pid N)"),
    ("ERROR: cannot write ~/out/a.pdf: denied", "cannot write <path>: denied"),
    ("no session 3f9a1c2e-77aa-4c1b-9e0d-0a1b2c3d4e5f for run 9f8e7d6c5b4a", "no session <id> for run <id>"),
    ("took 1.5s, deadbeef is a word and decade too", "took Ns, deadbeef is a word and decade too"),
    ("x" * 300, "x" * 119 + "…"),
    ("build decade2024 failed on 2026-12-04", "build <id> failed on N-N-N"),
])
def test_an_error_is_reduced_to_a_shape_that_groups_its_repeats(text, shape) -> None:
    assert ops_digest.error_shape(text) == shape


def test_a_tie_between_error_shapes_is_broken_the_same_way_every_time(home: Path) -> None:
    now = 1_700_000_000.0
    _recorded_run(home, [("db", False, "ERROR: zebra"), ("db", False, "ERROR: alpha")], now=now)

    assert ops_digest.run_digest(home, now=now).tool_calls.by_tool[0]["top_error"] == "alpha"


def test_a_very_long_error_line_costs_no_time_to_reduce() -> None:
    import time

    started = time.monotonic()
    shapes = [ops_digest.error_shape("ERROR: " + unit * 6000) for unit in ("a-", "-1", "aaaa-")]

    assert time.monotonic() - started < 0.2 and all(len(shape) <= 120 for shape in shapes)

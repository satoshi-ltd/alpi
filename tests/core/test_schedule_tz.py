from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from click.testing import CliRunner

from alpi import cli
from alpi.host import handlers, schedule as host_schedule, server as host_server
from alpi.scheduler import jobs_store
from alpi.scheduler import run as scheduler
from alpi.tools.schedule import Schedule

MADRID = ZoneInfo("Europe/Madrid")
UTC = timezone.utc


def _cron(expression: str, last: datetime, **extra) -> dict:
    return {"id": "job00001", "kind": "cron", "expression": expression, "prompt": "x", "last_run_at": last.isoformat(), **extra}


def test_a_cron_job_keeps_its_wall_clock_hour_across_the_autumn_change() -> None:
    job = _cron("0 9 * * *", datetime(2026, 10, 24, 7, 0, tzinfo=UTC), tz="Europe/Madrid")

    saturday = scheduler.next_fire(job, datetime(2026, 10, 24, 7, 30, tzinfo=UTC))
    assert saturday == datetime(2026, 10, 25, 8, 0, tzinfo=UTC)
    assert saturday.astimezone(MADRID).hour == 9

    job["last_run_at"] = saturday.isoformat()
    assert scheduler.next_fire(job, saturday + timedelta(minutes=1)) == datetime(2026, 10, 26, 8, 0, tzinfo=UTC)
    assert not scheduler.is_due(job, datetime(2026, 10, 26, 7, 59, tzinfo=UTC))
    assert scheduler.is_due(job, datetime(2026, 10, 26, 8, 0, tzinfo=UTC))


def test_a_cron_job_keeps_its_wall_clock_hour_across_the_spring_change() -> None:
    job = _cron("0 9 * * *", datetime(2027, 3, 27, 8, 0, tzinfo=UTC), tz="Europe/Madrid")

    assert scheduler.next_fire(job, datetime(2027, 3, 27, 9, 0, tzinfo=UTC)) == datetime(2027, 3, 28, 7, 0, tzinfo=UTC)


def test_the_zone_decides_the_hour_whatever_the_machine_zone_is() -> None:
    last = datetime(2026, 7, 1, 0, 0, tzinfo=UTC)
    expected = datetime(2026, 7, 1, 7, 0, tzinfo=UTC)

    for machine in (UTC, ZoneInfo("Asia/Bangkok"), ZoneInfo("America/New_York")):
        now = datetime(2026, 7, 1, 0, 30, tzinfo=UTC).astimezone(machine)
        assert scheduler.next_fire(_cron("0 9 * * *", last, tz="Europe/Madrid"), now) == expected


def test_a_job_without_a_zone_follows_the_clock_it_is_given_as_before() -> None:
    bangkok = ZoneInfo("Asia/Bangkok")
    job = _cron("0 9 * * *", datetime(2026, 7, 1, 0, 0, tzinfo=UTC))

    assert scheduler.next_fire(job, datetime(2026, 7, 1, 8, 0, tzinfo=bangkok)) == datetime(2026, 7, 1, 9, 0, tzinfo=bangkok)


def test_a_naive_run_at_is_read_in_the_zone_of_the_job_and_an_offset_wins() -> None:
    once = {"id": "job00002", "kind": "once", "prompt": "x", "run_at": "2026-10-25T09:00:00", "tz": "Europe/Madrid"}

    assert scheduler.next_fire(once, datetime(2026, 10, 20, tzinfo=UTC)) == datetime(2026, 10, 25, 8, 0, tzinfo=UTC)
    assert not scheduler.is_due(once, datetime(2026, 10, 25, 7, 59, tzinfo=UTC))
    assert scheduler.is_due(once, datetime(2026, 10, 25, 8, 0, tzinfo=UTC))

    once["run_at"] = "2026-10-25T09:00:00+07:00"
    assert scheduler.next_fire(once, datetime(2026, 10, 20, tzinfo=UTC)) == datetime(2026, 10, 25, 2, 0, tzinfo=UTC)


@pytest.mark.parametrize("stored", ["Mars/Olympus", "", 7, "../../etc/passwd", "x" * 80])
def test_a_stored_zone_that_is_not_one_never_fires_and_says_why(stored) -> None:
    job = _cron("* * * * *", datetime(2026, 1, 1, tzinfo=UTC), tz=stored)
    once = {"id": "job00002", "kind": "once", "prompt": "x", "run_at": "2026-01-01T00:00:00", "tz": stored}
    later = datetime(2026, 6, 1, tzinfo=UTC)

    assert not scheduler.is_due(job, later) and not scheduler.is_due(once, later)
    assert scheduler.next_fire(job, later) is None
    assert "IANA time zone" in scheduler.describe_tz(job)["tz_error"]
    assert scheduler.describe_tz(_cron("* * * * *", later)) == {}


def test_the_tool_sets_validates_and_clears_the_zone(tmp_home_no_env) -> None:
    tool = Schedule()
    added = tool.run(action="add", kind="cron", expression="0 9 * * *", prompt="say good morning", tz=" Europe/Madrid ")
    assert added.ok, added.error
    job = jobs_store.read(tmp_home_no_env)[0]
    assert job["tz"] == "Europe/Madrid"

    refused = tool.run(action="add", kind="cron", expression="0 9 * * *", prompt="say good night", tz="Madrid time")
    assert not refused.ok and "IANA time zone" in refused.error and len(jobs_store.read(tmp_home_no_env)) == 1

    bad = tool.run(action="update", id=job["id"], tz="CEST+2")
    assert not bad.ok and jobs_store.read(tmp_home_no_env)[0]["tz"] == "Europe/Madrid"

    assert tool.run(action="update", id=job["id"], tz="Asia/Bangkok").ok
    assert jobs_store.read(tmp_home_no_env)[0]["tz"] == "Asia/Bangkok"
    assert tool.run(action="update", id=job["id"], notify=True).ok
    assert jobs_store.read(tmp_home_no_env)[0]["tz"] == "Asia/Bangkok"
    assert tool.run(action="update", id=job["id"], tz="").ok
    assert "tz" not in jobs_store.read(tmp_home_no_env)[0]

    plain = tool.run(action="add", kind="cron", expression="0 8 * * *", prompt="say hello")
    assert plain.ok and "tz" not in jobs_store.read(tmp_home_no_env)[-1]


def test_the_console_sets_shows_and_clears_the_zone(tmp_home_no_env, monkeypatch) -> None:
    monkeypatch.setattr(cli, "_bootstrap", lambda h: None)
    jobs_store.update(tmp_home_no_env, lambda _jobs: [_cron("0 9 * * *", datetime(2026, 1, 1, tzinfo=UTC))])
    runner = CliRunner()

    done = runner.invoke(cli.main, ["schedule", "tz", "job00001", "Europe/Madrid"])
    assert done.exit_code == 0 and "follows Europe/Madrid" in done.output
    assert "tz:Europe/Madrid" in runner.invoke(cli.main, ["schedule", "list"]).output
    assert json.loads(runner.invoke(cli.main, ["schedule", "list", "--json"]).output)[0]["tz"] == "Europe/Madrid"

    wrong = runner.invoke(cli.main, ["schedule", "tz", "job00001", "Nowhere/Land"])
    assert wrong.exit_code == 1 and jobs_store.read(tmp_home_no_env)[0]["tz"] == "Europe/Madrid"
    assert runner.invoke(cli.main, ["schedule", "tz", "nojob", "UTC"]).exit_code == 1

    cleared = runner.invoke(cli.main, ["schedule", "tz", "job00001"])
    assert cleared.exit_code == 0 and "tz" not in jobs_store.read(tmp_home_no_env)[0]
    assert "tz:" not in runner.invoke(cli.main, ["schedule", "list"]).output


@pytest.mark.asyncio
async def test_the_host_verb_sets_and_lists_the_zone(tmp_path: Path, monkeypatch) -> None:
    home = tmp_path / "h"
    home.mkdir()
    monkeypatch.setattr(handlers, "_resolve_home", lambda p: home)
    jobs_store.update(home, lambda _jobs: [_cron("0 9 * * *", datetime(2026, 1, 1, tzinfo=UTC))])
    srv = host_server.Server(home=home)
    host_schedule.register(srv)

    async def call(method: str, **params) -> dict:
        return await srv._dispatch({"id": "r", "method": method, "params": {"profile": "default", **params}})

    assert (await call("host.schedule.set_tz", id="job00001", tz="Europe/Madrid"))["result"] == {"ok": True, "tz": "Europe/Madrid"}
    listed = (await call("host.schedule.list"))["result"]["jobs"][0]
    assert listed["tz"] == "Europe/Madrid" and "tz_error" not in listed

    refused = await call("host.schedule.set_tz", id="job00001", tz="Nowhere/Land")
    assert refused["error"]["code"] == -32602 and jobs_store.read(home)[0]["tz"] == "Europe/Madrid"
    assert (await call("host.schedule.set_tz", id="missing1", tz="UTC"))["error"]["code"] == -32004

    assert (await call("host.schedule.set_tz", id="job00001", tz=None))["result"] == {"ok": True, "tz": None}
    assert "tz" not in jobs_store.read(home)[0]


def test_a_fixed_hour_inside_the_repeated_hour_fires_once_on_the_autumn_change() -> None:
    first = datetime(2026, 10, 25, 0, 30, tzinfo=UTC)
    job = _cron("30 2 * * *", datetime(2026, 10, 24, 12, 0, tzinfo=UTC), tz="Europe/Madrid")

    assert scheduler.next_fire(job, datetime(2026, 10, 24, 13, 0, tzinfo=UTC)).astimezone(UTC) == first

    job["last_run_at"] = first.isoformat()
    assert scheduler.next_fire(job, first + timedelta(minutes=5)).astimezone(UTC) == datetime(2026, 10, 26, 1, 30, tzinfo=UTC)
    assert not scheduler.is_due(job, datetime(2026, 10, 25, 1, 31, tzinfo=UTC))


def test_a_fixed_hour_inside_the_skipped_hour_fires_once_on_the_spring_change() -> None:
    job = _cron("30 2 * * *", datetime(2027, 3, 27, 12, 0, tzinfo=UTC), tz="Europe/Madrid")

    first = scheduler.next_fire(job, datetime(2027, 3, 27, 13, 0, tzinfo=UTC))
    assert first is not None and first.astimezone(UTC).date().isoformat() == "2027-03-28"

    job["last_run_at"] = first.isoformat()
    assert scheduler.next_fire(job, first + timedelta(minutes=5)) == datetime(2027, 3, 29, 0, 30, tzinfo=UTC)


def test_an_every_half_hour_job_follows_elapsed_time_through_the_repeated_hour() -> None:
    job = _cron("*/30 * * * *", datetime(2026, 10, 25, 0, 30, tzinfo=UTC), tz="Europe/Madrid")
    seen = []
    for _ in range(4):
        nxt = scheduler.next_fire(job, datetime.fromisoformat(job["last_run_at"]) + timedelta(minutes=1))
        seen.append(nxt.astimezone(UTC).strftime("%H:%M"))
        job["last_run_at"] = nxt.isoformat()

    assert seen == ["01:00", "01:30", "02:00", "02:30"]


def test_a_once_job_whose_zone_is_not_one_is_not_reported_spent() -> None:
    once = {
        "id": "job00002", "kind": "once", "prompt": "x", "run_at": "2026-10-25T09:00:00", "tz": "Mars/Olympus",
        "last_run_at": datetime(2026, 10, 1, tzinfo=UTC).isoformat(), "last_run_status": "ok",
    }

    assert not scheduler._once_spent(once)
    assert scheduler.job_state(once, datetime(2026, 11, 1, tzinfo=UTC)) == ("none", None)


def test_the_same_job_in_two_zones_is_not_a_duplicate(tmp_home_no_env) -> None:
    tool = Schedule()
    assert tool.run(action="add", kind="cron", expression="0 9 * * *", prompt="say good morning", tz="Europe/Madrid").ok
    assert tool.run(action="add", kind="cron", expression="0 9 * * *", prompt="say good morning", tz="Asia/Bangkok").ok
    again = tool.run(action="add", kind="cron", expression="0 9 * * *", prompt="say good morning", tz="Asia/Bangkok")

    assert not again.ok and len(jobs_store.read(tmp_home_no_env)) == 2
    assert tool.run(action="update", id=jobs_store.read(tmp_home_no_env)[0]["id"], tz="local").ok
    assert "tz" not in jobs_store.read(tmp_home_no_env)[0]

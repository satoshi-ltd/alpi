"""Account dispatch for the `email` tool — multi-account resolution by id/address."""

from __future__ import annotations

import json
from pathlib import Path

from alpi.mail import accounts as accounts_mod
from alpi.tools import email as email_tool


def _isolate(monkeypatch, tmp_path: Path) -> None:
    import alpi.home as home_mod
    monkeypatch.setattr(home_mod, "_ROOT", tmp_path)
    monkeypatch.delenv("ALPI_PROFILE", raising=False)
    monkeypatch.delenv("ALPI_HOME", raising=False)


def _add_imap(tmp_path: Path, address: str) -> str:
    return accounts_mod.add_imap(
        tmp_path,
        address=address,
        password="pw",
        imap_host="imap.x.com",
        smtp_host="smtp.x.com",
    )


def _seed_gmail_token(tmp_path: Path, account_id: str) -> None:
    p = accounts_mod.gmail_token_path(tmp_path, account_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({
        "email": "me@gmail.com",
        "access_token": "fake",
        "refresh_token": "fake-refresh",
        "expires_at": 9999999999,
    }))


def test_no_accounts_errors_cleanly(monkeypatch, tmp_path: Path) -> None:
    _isolate(monkeypatch, tmp_path)
    client, err = email_tool._resolve_client("")
    assert client is None
    assert "no email account" in err.lower()


def test_only_imap_auto_picks_imap(monkeypatch, tmp_path: Path) -> None:
    _isolate(monkeypatch, tmp_path)
    _add_imap(tmp_path, "me@x.com")
    client, err = email_tool._resolve_client("")
    assert err is None
    assert client.__class__.__name__ == "ImapClient"


def test_only_gmail_auto_picks_gmail(monkeypatch, tmp_path: Path) -> None:
    _isolate(monkeypatch, tmp_path)
    acct = accounts_mod.add_gmail(tmp_path, address="me@gmail.com")
    _seed_gmail_token(tmp_path, acct)
    client, err = email_tool._resolve_client("")
    assert err is None
    assert client.__class__.__name__ == "GmailClient"
    assert client.account_id == acct


def test_multiple_configured_requires_explicit_account(
    monkeypatch, tmp_path: Path,
) -> None:
    _isolate(monkeypatch, tmp_path)
    _add_imap(tmp_path, "me@x.com")
    acct = accounts_mod.add_gmail(tmp_path, address="me@gmail.com")
    _seed_gmail_token(tmp_path, acct)
    client, err = email_tool._resolve_client("")
    assert client is None
    assert "multiple accounts" in err.lower()


def test_resolve_by_id(monkeypatch, tmp_path: Path) -> None:
    _isolate(monkeypatch, tmp_path)
    imap_id = _add_imap(tmp_path, "me@work.com")
    acct = accounts_mod.add_gmail(tmp_path, address="me@gmail.com")
    _seed_gmail_token(tmp_path, acct)

    imap_client, err = email_tool._resolve_client(imap_id)
    assert err is None
    assert imap_client.__class__.__name__ == "ImapClient"

    gmail_client, err = email_tool._resolve_client(acct)
    assert err is None
    assert gmail_client.__class__.__name__ == "GmailClient"


def test_resolve_by_address(monkeypatch, tmp_path: Path) -> None:
    _isolate(monkeypatch, tmp_path)
    _add_imap(tmp_path, "Me@Work.com")
    acct = accounts_mod.add_gmail(tmp_path, address="me@gmail.com")
    _seed_gmail_token(tmp_path, acct)

    client, err = email_tool._resolve_client("Me@Work.com")
    assert err is None
    assert client.__class__.__name__ == "ImapClient"
    assert client.address == "Me@Work.com"


def test_unknown_account_errors(monkeypatch, tmp_path: Path) -> None:
    _isolate(monkeypatch, tmp_path)
    _add_imap(tmp_path, "me@x.com")
    client, err = email_tool._resolve_client("nobody@elsewhere.com")
    assert client is None
    assert "not configured" in err.lower()


def test_an_account_is_found_by_address_type_or_domain_when_only_one_fits(monkeypatch, tmp_path: Path) -> None:
    _isolate(monkeypatch, tmp_path)
    work = _add_imap(tmp_path, "ana@acme.example")
    home = _add_imap(tmp_path, "ana@home.example")
    rows = {r["id"]: r for r in accounts_mod.list_accounts(tmp_path)}
    available = sorted(rows)

    for named, expected in (
        ("ana@acme.example", work), ("ANA@Acme.Example", work), (work, work),
        ("acme.example", work), ("@home.example", home),
    ):
        assert email_tool._named_account(named, rows, available) == (expected, None), named

    client, err = email_tool._resolve_client("acme.example")
    assert err is None and client is not None


def test_a_name_that_fits_several_accounts_fails_naming_them(monkeypatch, tmp_path: Path) -> None:
    _isolate(monkeypatch, tmp_path)
    first = _add_imap(tmp_path, "ana@acme.example")
    second = _add_imap(tmp_path, "bo@acme.example")
    rows = {r["id"]: r for r in accounts_mod.list_accounts(tmp_path)}

    for named in ("imap", "acme.example"):
        target, problem = email_tool._named_account(named, rows, sorted(rows))
        assert target is None and "matches several accounts" in problem and first in problem and second in problem
    assert email_tool._named_account("gmail", rows, sorted(rows)) == (
        None, f"account 'gmail' not configured. Configured: {sorted(rows)}",
    )


def test_a_unique_type_names_its_account(monkeypatch, tmp_path: Path) -> None:
    _isolate(monkeypatch, tmp_path)
    only = _add_imap(tmp_path, "ana@acme.example")
    rows = {r["id"]: r for r in accounts_mod.list_accounts(tmp_path)}

    assert email_tool._named_account("imap", rows, sorted(rows)) == (only, None)
    assert email_tool._named_account("IMAP", rows, sorted(rows)) == (only, None)


def test_a_parent_domain_and_a_gmail_type_find_their_account_and_a_bare_tld_does_not(monkeypatch, tmp_path: Path) -> None:
    _isolate(monkeypatch, tmp_path)
    work = _add_imap(tmp_path, "ana@partner.acme.example")
    gmail = accounts_mod.add_gmail(tmp_path, address="me@gmail.com")
    _seed_gmail_token(tmp_path, gmail)
    rows = {r["id"]: r for r in accounts_mod.list_accounts(tmp_path)}
    available = sorted(aid for aid, r in rows.items() if r["configured"])

    assert email_tool._named_account("acme.example", rows, available) == (work, None)
    assert email_tool._named_account("gmail", rows, available) == (gmail, None)
    for loose in ("example", "com", " ", "@", "cme.example"):
        target, problem = email_tool._named_account(loose, rows, available)
        assert target is None and "not configured" in problem, loose


def test_an_account_that_is_declared_but_not_set_up_still_makes_a_name_ambiguous(monkeypatch, tmp_path: Path) -> None:
    _isolate(monkeypatch, tmp_path)
    ready = _add_imap(tmp_path, "ana@acme.example")
    pending = accounts_mod.add_gmail(tmp_path, address="bo@acme.example")
    rows = {r["id"]: r for r in accounts_mod.list_accounts(tmp_path)}
    available = [aid for aid, r in rows.items() if r["configured"]]
    assert available == [ready]

    target, problem = email_tool._named_account("acme.example", rows, available)

    assert target is None and ready in problem and pending in problem
    assert email_tool._named_account("gmail", rows, available)[0] is None

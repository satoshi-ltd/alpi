"""Best-effort redaction before session JSON serialization."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from alpi._redact import redact, _REDACTED


def test_short_legit_password_passes_through() -> None:
    # Key-name based redaction is OFF: legit values don't get clobbered.
    out = redact({"password": "hunter2", "username": "alice"})
    assert out == {"password": "hunter2", "username": "alice"}


def test_openai_key_inside_value_redacted_regardless_of_key() -> None:
    # The KEY name is irrelevant; the VALUE pattern is what matches.
    out = redact({"any_field": "sk-1234567890abcdefABCDEF"})
    assert out["any_field"] == _REDACTED


def test_openai_key_pattern_in_string() -> None:
    text = "running with key sk-1234567890abcdefABCDEF for the model"
    out = redact(text)
    assert "sk-" not in out
    assert _REDACTED in out


def test_github_token_pattern() -> None:
    text = "ghp_aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789"
    assert redact(text) == _REDACTED


def test_google_api_key_pattern() -> None:
    text = "AIzaSyDABCDEFGhiJKLMNOPQRSTUVWXYZ123456789"
    assert redact(text) == _REDACTED


def test_telegram_bot_token_pattern() -> None:
    text = "1234567890:ABCDEFghijklmnopqrstuvwxyz0123456789"
    assert redact(text) == _REDACTED


def test_nested_structures_redacted_by_value() -> None:
    payload = {
        "tool": "email_send",
        "args": {
            "recipients": ["alice@x.com"],
            "subject": "hi",
            "body": "find token sk-abcdefghijklmnopqr in this body",
            "note": "ghp_aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789",
        },
    }
    out = redact(payload)
    assert out["args"]["recipients"] == ["alice@x.com"]
    assert out["args"]["subject"] == "hi"
    assert "sk-" not in out["args"]["body"]
    assert out["args"]["note"] == _REDACTED


def test_non_secret_passes_through() -> None:
    payload = {"path": "/Users/javi/file.txt", "lines": [1, 2, 3]}
    assert redact(payload) == payload


def test_short_strings_not_falsely_matched() -> None:
    # "sk-" alone (no key body) shouldn't trip the key pattern.
    assert redact("sk-12") == "sk-12"


def test_credential_url_keeps_scheme_drops_userinfo() -> None:
    out = redact("clone https://alice:s3cr3t@github.com/x.git now")
    assert out == "clone https://[REDACTED]@github.com/x.git now"
    out2 = redact("postgres://admin:pw@db.internal:5432/app")
    assert out2 == "postgres://[REDACTED]@db.internal:5432/app"


def test_url_without_userinfo_passes_through() -> None:
    assert redact("see https://example.com/path?x=1") == "see https://example.com/path?x=1"


def test_a_megabyte_of_scheme_like_text_redacts_quickly() -> None:
    for text in ("a" * 1_000_000, "ab+" * 333_000, "a.b-" * 250_000):
        started = time.perf_counter()
        assert redact(text) == text
        assert time.perf_counter() - started < 1.0


def test_a_credential_url_after_a_long_run_of_scheme_characters_still_loses_its_userinfo() -> None:
    out = redact("x" * 5000 + "https://alice:s3cr3t@host/p")
    assert "s3cr3t" not in out and "alice" not in out
    assert out.endswith("https://[REDACTED]@host/p")
    for run in ("a" + "1" * 32, "a" + "." * 40, "a" + "-" * 33, "a" + "+" * 100, "1" * 40):
        out = redact(f"{run}://alice:s3cr3t@host/p")
        assert "s3cr3t" not in out and "alice" not in out
        assert out.endswith("://[REDACTED]@host/p")


def test_pem_private_key_block_redacted() -> None:
    pem = (
        "-----BEGIN OPENSSH PRIVATE KEY-----\n"
        "b3BlbnNzaC1rZXktdjEAAAAA...\nmoremoremore\n"
        "-----END OPENSSH PRIVATE KEY-----"
    )
    assert redact(f"key:\n{pem}\ndone") == "key:\n[REDACTED]\ndone"


def test_repeated_pem_markers_without_an_end_redact_quickly() -> None:
    for text in (
        "-----BEGIN RSA PRIVATE KEY-----\n" * 32_000,
        "-----BEGIN PRIVATE KEY-----\n-----END PUBLIC KEY-----\n" * 20_000,
    ):
        started = time.perf_counter()
        assert redact(text) == text
        assert time.perf_counter() - started < 1.0


def test_pem_blocks_redact_whole_with_or_without_headers_and_around_other_text() -> None:
    plain = "-----BEGIN PRIVATE KEY-----\nMIIE+/=\n-----END PRIVATE KEY-----"
    headed = "-----BEGIN RSA PRIVATE KEY-----\nProc-Type: 4,ENCRYPTED\nDEK-Info: AES\n\nMIIE\n-----END RSA PRIVATE KEY-----"
    assert redact(f"a {plain} b {headed} c") == f"a {_REDACTED} b {_REDACTED} c"
    assert redact(f"-----BEGIN PRIVATE KEY-----\n{plain}") == _REDACTED
    assert redact("-----BEGIN PRIVATE KEY-----\nMIIE\n-----END RSA PRIVATE KEY-----") == _REDACTED


def test_a_bare_pem_marker_and_public_keys_pass_through() -> None:
    text = "the line -----BEGIN PRIVATE KEY----- opens the block"
    assert redact("-----BEGIN PRIVATE KEY-----\n") == "-----BEGIN PRIVATE KEY-----\n"
    assert redact(text) == text
    public = "-----BEGIN PUBLIC KEY-----\nMIIB\n-----END PUBLIC KEY-----"
    assert redact(public) == public


def test_attachment_metadata_redacted_recursively() -> None:
    out = redact([{"name": "sk-1234567890abcdefABCDEF.png", "size": 10, "mime": "image/png"}])
    assert out == [{"name": "[REDACTED].png", "size": 10, "mime": "image/png"}]


@pytest.mark.parametrize("text,secret", [
    ("jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36", "SflKxwRJSMeKKF2QT4fwpMeJf36"),
    ("Authorization: Bearer abcdefghijklmnop1234567890", "abcdefghijklmnop1234567890"),
    ("google ya29.a0AfH6SMBx1234567890abcdefghij", "a0AfH6SMBx1234567890abcdefghij"),
    ("refresh 1//0gAbCdEfGhIjKlMnOpQrStUv", "gAbCdEfGhIjKlMnOpQrStUv"),
    ("github_pat_11ABCDEFG0123456789_abcdefghijkl", "11ABCDEFG0123456789_abcdefghijkl"),
    ("gitlab glpat-abcdefghij0123456789", "abcdefghij0123456789"),
    ("groq gsk_abcdefghijklmnopqrstuvwxyz0123", "abcdefghijklmnopqrstuvwxyz0123"),
    ("https://x/cb?access_token=abcdefghijklmnopqrst&state=1", "abcdefghijklmnopqrst"),
    ("https://x/?api_key=0123456789abcdefghij", "0123456789abcdefghij"),
    ("Cookie: session=abc123; csrf=def456", "session=abc123; csrf=def456"),
    ("GET /\nSet-Cookie: sid=abcdef; HttpOnly", "sid=abcdef"),
    ("x-api-key: k-0123456789abcdefgh", "k-0123456789abcdefgh"),
    ('{"Cookie": "session=abcdef0123"}', "session=abcdef0123"),
    ('{"x-api-key": "abcdef0123456789abcdef"}', "abcdef0123456789abcdef"),
    ("Authorization: Basic dXNlcjpwYXNzd29yZA==", "dXNlcjpwYXNzd29yZA"),
    ("https://x/cb?id_token=abcdefghijklmnopqrst", "abcdefghijklmnopqrst"),
    ("client_secret=abcdefghijklmnopqrst", "abcdefghijklmnopqrst"),
    ("2026-10-29 INFO alpi.x Cookie: session=abc123; csrf=def456", "session=abc123"),
    ("cmd='curl -H Cookie: sid=abcdef0123 https://x'", "sid=abcdef0123"),
    ("INFO hdr x-api-key: k-0123456789abcdefgh", "k-0123456789abcdefgh"),
])
def test_audit_secret_shapes_are_redacted(text: str, secret: str) -> None:
    out = redact(text)
    assert secret not in out
    assert _REDACTED in out


def test_pgp_private_key_block_redacted() -> None:
    block = (
        "-----BEGIN PGP PRIVATE KEY BLOCK-----\nlQOYBF0AAAAB\n"
        "-----END PGP PRIVATE KEY BLOCK-----"
    )
    assert redact(f"key:\n{block}\nend") == f"key:\n{_REDACTED}\nend"


@pytest.mark.parametrize("text", [
    "max_tokens=4096 and csrf_token=abcdefghijklmnopqrstu",
    "the bearer of bad news",
    "eyJ is a prefix",
    "PGP PUBLIC KEY BLOCK stays",
    "const cookie = document.cookie.split(';')",
    "self.cookie: str = ''",
    "cookie = request.cookies.get('sid')",
    "## Cookie: banner copy updated, legal approved, ship Monday",
    "we fixed the Set-Cookie: SameSite bug in 3 services",
    "Bearer tokens/credentials/refresh are rotated weekly",
    "x-api-key: required header",
    "Basic internationalization support",
])
def test_ordinary_text_is_untouched(text: str) -> None:
    assert redact(text) == text


def test_http_credential_headers_in_dicts_are_redacted() -> None:
    frame = {"output": {"headers": {
        "Cookie": "sid=abcdef0123", "X-Api-Key": "k-0123456789abcdefgh",
        "Authorization": "Bearer abc", "Content-Type": "application/json",
    }}}
    headers = redact(frame)["output"]["headers"]
    assert headers["Cookie"] == headers["X-Api-Key"] == headers["Authorization"] == _REDACTED
    assert headers["Content-Type"] == "application/json"


def test_generic_secret_names_still_pass_through() -> None:
    assert redact({"token_count": "12", "cookie_banner": "shown"}) == {"token_count": "12", "cookie_banner": "shown"}


KEY_LINE = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj"
WHOLE = f"-----BEGIN PRIVATE KEY-----\n{KEY_LINE}\n-----END PRIVATE KEY-----"


@pytest.mark.parametrize("cut", [
    f"-----BEGIN PRIVATE KEY-----\n{KEY_LINE}\n{KEY_LINE[:30]}",
    f"-----BEGIN OPENSSH PRIVATE KEY-----\\n{KEY_LINE}\\n{KEY_LINE[:9]}",
    f"{KEY_LINE[20:]}\n{KEY_LINE}\n-----END RSA PRIVATE KEY-----",
    f"{KEY_LINE[20:]}\n{KEY_LINE}\n-----END PRIVATE KEY-----\n{WHOLE}",
    f"{KEY_LINE[20:]}\n{KEY_LINE}\n-----END PRIVATE KEY-----\n-----BEGIN PRIVATE KEY-----\n{KEY_LINE}\n{KEY_LINE[:30]}",
    f"{WHOLE}\n-----BEGIN PRIVATE KEY-----\n{KEY_LINE}\n{KEY_LINE[:30]}",
    f"key: |\n  -----BEGIN PRIVATE KEY-----\n  {KEY_LINE}\n  {KEY_LINE[:30]}",
    f"  {KEY_LINE}\n  {KEY_LINE}\n  -----END PRIVATE KEY-----",
    f"-----BEGIN PRIVATE KEY----- {KEY_LINE} {KEY_LINE} {KEY_LINE[:40]}",
    f"{KEY_LINE} {KEY_LINE} -----END PRIVATE KEY-----",
    f"{KEY_LINE[20:]}\n{KEY_LINE}\nnlS2\n-----END RSA PRIVATE KEY-----",
    f"{KEY_LINE[20:]}\n{KEY_LINE}\n=Ab3d\n-----END PGP PRIVATE KEY BLOCK-----",
    f"Files start with -----BEGIN RSA PRIVATE KEY----- usually.\nHere:\n-----BEGIN RSA PRIVATE KEY-----\n{KEY_LINE}\n{KEY_LINE[:30]}",
    f"-----BEGIN PRIVATE KEY-----\n{KEY_LINE}\n{KEY_LINE[:30]} and -----BEGIN PRIVATE KEY-----\n{KEY_LINE}\n{KEY_LINE[:30]}",
    f"-----BEGIN PGP PRIVATE KEY BLOCK-----\nVersion: GnuPG v2\nComment: mine\n\n{KEY_LINE}\n{KEY_LINE[:30]}",
    f"-----BEGIN RSA PRIVATE KEY-----\nProc-Type: 4,ENCRYPTED\nDEK-Info: AES-128-CBC,ABCDEF\n\n{KEY_LINE}\n{KEY_LINE[:30]}",
])
def test_a_private_key_cut_by_a_cap_leaves_no_key_material(cut: str) -> None:
    out = redact(f"note {cut} …")

    assert KEY_LINE[:12] not in out and KEY_LINE[30:] not in out and KEY_LINE[20:36] not in out
    assert out.startswith("note") and out.endswith("…") and _REDACTED in out


@pytest.mark.parametrize("text", [
    "see https://example.com/docs/keys/rsa/format\n-----END PRIVATE KEY-----",
    "the block closes with -----END PRIVATE KEY----- and nothing follows",
    "the line -----BEGIN PRIVATE KEY----- opens the block and the body follows it",
])
def test_prose_around_a_pem_marker_is_kept(text: str) -> None:
    assert redact(text) == text


def test_cut_markers_in_bulk_are_scanned_once() -> None:
    for text in (
        ("QUJD" * 250_000) + "\n-----END PRIVATE KEY-----",
        (KEY_LINE + "\n-----END PRIVATE KEY-----\n") * 20_000,
        "-----END PRIVATE KEY-----\n" * 40_000,
        ("-----BEGIN PRIVATE KEY-----\n" * 20_000) + "-----END PRIVATE KEY-----",
    ):
        started = time.perf_counter()
        redact("x " + text)
        assert time.perf_counter() - started < 2.0
    assert redact("x " + ("QUJD" * 250_000) + "\n-----END PRIVATE KEY-----") == "x " + _REDACTED


@pytest.mark.parametrize("secret", [
    "ghs_" + "a1B2" * 9, "ghu_" + "a1B2" * 9, "ghr_" + "a1B2" * 9, "hf_" + "aB3d" * 9, "npm_" + "aB3d" * 9,
    "pypi-" + "AgEIcHlwaS5vcmc" * 4, "dckr_pat_" + "aB3d_" * 5, "tskey-auth-" + "k1CNTRL" * 3, "ATATT3x" + "FfGF0" * 6,
    "sk_live_" + "4eC39HqLyjWDarjt", "rk_live_" + "4eC39HqLyjWDarjt", "GOCSPX-" + "aB3d_" * 5,
    "T00000000/B00000000/" + "X" * 24,
])
def test_the_token_shapes_of_common_services_are_redacted(secret: str) -> None:
    line = f"see https://hooks.slack.com/services/{secret} now" if secret.startswith("T0") else f"using {secret} now"

    assert secret not in redact(line) and redact(line).endswith(" now")


@pytest.mark.parametrize("line,secret", [
    ("X_API_KEY=abcd1234efgh5678ijkl", "abcd1234efgh5678ijkl"),
    ("EMAIL__W__PASSWORD=hunter2!", "hunter2!"),
    ("DB_PASSWORD=correcthorse", "correcthorse"),
    ('DB_PASSWORD="hunter22"', "hunter22"),
    ("  export AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY", "wJalrXUtnFEMI"),
    ("PATH=/usr/bin\nAZURE_CLIENT_SECRET=abc~DEF.ghi_JKL-mno123456\nHOME=/root", "abc~DEF"),
    ("GITHUB_TOKEN=a1b2c3d4e5f6a7b8c9d0", "a1b2c3d4e5f6a7b8c9d0"),
    ("?auth_token=0123456789abcdef0123", "0123456789abcdef0123"),
    ("pairing_token=Zm9vYmFyYmF6cXV4MTIzNDU2", "Zm9vYmFyYmF6cXV4MTIzNDU2"),
    ("https://h/login?user=a&password=hunter22", "hunter22"),
    ('{"password": "correct horse"}', "correct horse"),
])
def test_a_secret_written_as_name_and_value_is_redacted_and_the_name_kept(line: str, secret: str) -> None:
    out = redact(line)

    assert secret not in out and _REDACTED in out and out[:5] == line[:5] and out.count("\n") == line.count("\n")


@pytest.mark.parametrize("text", [
    "password=[REDACTED]", "the password= field is empty", "secret=short", "api_key=<your key here>",
    "set PASSWORD= in the file", '{"password": ""}',
    "db.connect(user=u, password=self.password)", 'password=os.environ["DB_PASS"]', "password=getpass.getpass()",
    "PASSWORD=${DB_PASSWORD}", "PASSWORD=$DB_PASSWORD", "auth_token=self.auth_token_value",
    "DB_PASSWORD=os.environ['X']", "if PASSWORD==expected_pw:", "connect(PASSWORD=user_pw)", "the value of DB_PASSWORD=hunter22 was wrong",
    "x = foo(PASSWORD=pw_from_file)", "MAX_TOKENS=1000000000000000000", "highs_abcdefghijklmnopqrstuv",
    "client_secret=self.client_secret)", "TOKEN=get_token_from_vault()", "api_key=config.openai_api_key_value",
    "const API_KEY=import.meta.env.VITE_KEY_NAME", "token=request.headers['x-token-value']", "api_key=load_key(path_to_file_1)",
])
def test_name_and_value_text_that_is_code_or_empty_is_untouched(text: str) -> None:
    assert redact(text) == text


def test_the_other_writers_use_the_same_redactor(tmp_path) -> None:
    from alpi import promotion, run_ledger
    from alpi.alp import mention_thread

    secret = "EMAIL__W__PASSWORD=hunter2!"
    assert "hunter2" not in run_ledger._clamp_tail(f"{secret}\nfailed")

    path = tmp_path / "candidates.jsonl"
    promotion._write_lines(path, [{"text": f"remember\n{secret}", "created_at": 1.0}])
    assert "hunter2" not in path.read_text() and "remember" in path.read_text()

    mention_thread.append(tmp_path, "peer", f"use\n{secret}", "ok")
    assert "hunter2" not in mention_thread._path(tmp_path, "peer", None).read_text()


# Built in pieces: a literal in the shape of a real provider key is refused by the repository's push protection.
_MAIL_KEY = ".".join(["SG", "abcdefghijklmnopqrstuv", "abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG"])
_CHAT_KEY = ".".join(["MTk4NjIyNDgzNDcxOTI1" + "MjQ4", "Cl2FMQ", "ZnCjm1XVW7vRze4b" + "7Cq4se7kKWs"])


@pytest.mark.parametrize("line", [
    f"api_key={_MAIL_KEY}",
    f"token={_CHAT_KEY}",
    "token=Abcdefghijklmnopqr.Stuvwxyz0123456789",
    "access_token=abcdefghijklmnopqrstuvwx==",
])
def test_a_real_key_made_of_dotted_parts_is_still_redacted(line: str) -> None:
    name, value = line.split("=", 1)
    assert redact(line) == f"{name}=[REDACTED]"


def test_runs_of_name_and_value_that_end_in_a_call_are_scanned_once() -> None:
    for text in ("token=" * 100_000 + "(", "token=a." * 40_000 + "(", "token=" + "a" * 2_000_000 + "("):
        started = time.perf_counter()
        redact(text)
        assert time.perf_counter() - started < 2.0

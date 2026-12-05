"""Unit tests for web_fetch (HTML → Markdown conversion)."""

from __future__ import annotations

from alpi.tools.web_fetch import _html_to_markdown


def test_strips_scripts_and_styles() -> None:
    html = """
    <html><head><style>body{color:red}</style>
    <script>alert('hi')</script></head>
    <body><h1>Hello</h1><p>World</p></body></html>
    """
    md = _html_to_markdown(html)
    assert "alert" not in md
    assert "color:red" not in md
    assert "Hello" in md
    assert "World" in md


def test_keeps_links_by_default() -> None:
    html = '<p>Go to <a href="https://example.com">example</a> now.</p>'
    md = _html_to_markdown(html, strip_links=False)
    assert "example" in md
    assert "https://example.com" in md


def test_strip_links_removes_urls() -> None:
    html = '<p>Go to <a href="https://example.com">example</a> now.</p>'
    md = _html_to_markdown(html, strip_links=True)
    assert "example" in md
    assert "https://example.com" not in md


def test_headings_preserved() -> None:
    html = "<h1>Title</h1><h2>Subtitle</h2><p>Body</p>"
    md = _html_to_markdown(html)
    assert "# Title" in md
    assert "## Subtitle" in md


def test_collapses_blank_lines() -> None:
    html = "<p>a</p><br/><br/><br/><br/><p>b</p>"
    md = _html_to_markdown(html)
    assert "\n\n\n" not in md


def test_a_local_address_the_agent_asked_for_is_refused_with_the_route_that_works() -> None:
    from alpi.tools.web_extract import WebExtract
    from alpi.tools.web_fetch import WebFetch

    local = (
        "http://127.0.0.1:8123/status.json", "http://localhost:8123/", "http://[::1]:8123/",
        "http://[::ffff:127.0.0.1]:8123/", "http://someone@127.0.0.1/",
    )
    for url in local:
        refused = WebFetch().run(url=url)
        assert not refused.ok and refused.error.startswith("refused: ") and "`terminal` request" in refused.error, url
    assert "`terminal` request" in WebExtract().run(url="http://127.0.0.1:8123/status.json", question="build?").error

    elsewhere = (
        "http://10.0.0.5/", "http://169.254.169.254/latest/meta-data/", "ftp://127.0.0.1/",
        "http://127.0.0.1@10.0.0.5/",
    )
    for url in elsewhere:
        refused = WebFetch().run(url=url)
        assert not refused.ok and "terminal" not in refused.error, url

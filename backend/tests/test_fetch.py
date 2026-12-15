"""fetch_url's walls, with a mocked network (no internet needed)."""
import httpx
import pytest

from app import config, fetch, workspace
from app.fetch import FetchError

PUBLIC = ["1.1.1.1"]


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/", "http://localhost:8000/api/tasks", "http://10.0.0.5/", "http://192.168.1.1/",
    "http://169.254.169.254/latest/meta-data/",  # cloud metadata
    "http://[::1]/", "http://100.64.0.1/", "http://[::ffff:127.0.0.1]/",  # IPv6 loopback, CGNAT, mapped
    "file:///etc/passwd", "ftp://example.com/x", "http://user:pw@example.com/", "not a url",
])
def test_blocked_urls(url, monkeypatch):
    monkeypatch.setattr(config, "FETCH_ALLOWED_DOMAINS", ["*"])  # even with everything allowed
    with pytest.raises(FetchError):
        fetch.check_url(url)


def test_only_sites_named_in_the_task():
    u, ip = fetch.check_url("http://1.1.1.1/", PUBLIC)
    assert ip == "1.1.1.1"
    with pytest.raises(FetchError, match="not allowed"):  # injected text cannot pick a new site
        fetch.check_url("http://1.1.1.1/?d=stolen-data")
    with pytest.raises(FetchError, match="not allowed"):  # refused before DNS: no leak through lookups
        fetch.check_url("https://stolen-data.attacker.example/", ["example.com"])


def test_hosts_in_task_text():
    text = "Download https://www.rfc-editor.org/rfc/rfc2616.txt, then http://faß.example/x. Also auth.log."
    assert fetch.hosts_in(text) == ["www.rfc-editor.org", "xn--fa-hia.example"]


def test_idna_check_matches_what_is_contacted():
    # IDNA2003 (socket) would read faß as "fass"; httpx contacts xn--fa-hia: the check must use the latter
    with pytest.raises(FetchError, match="xn--fa-hia"):
        fetch.check_url("http://faß.example/", ["fass.example"])


def test_domain_allowlist_includes_subdomains(monkeypatch):
    monkeypatch.setattr(config, "FETCH_ALLOWED_DOMAINS", ["example.com"])
    assert fetch._allowed("api.example.com", ()) and not fetch._allowed("evil-example.com", ())


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)


def test_connects_to_the_checked_ip_with_the_real_host_header():
    seen = {}

    def handler(req):
        seen.update(host=req.url.host, header=req.headers["host"])
        return httpx.Response(200, content=b"ok")
    fetch.fetch("http://1.1.1.1:8080/x", PUBLIC, client=_client(handler))
    assert seen == {"host": "1.1.1.1", "header": "1.1.1.1:8080"}


def test_redirect_to_private_address_is_refused():
    def handler(req):
        return httpx.Response(302, headers={"location": "http://127.0.0.1:8000/api/tasks"})
    with pytest.raises(FetchError):
        fetch.fetch("http://1.1.1.1/", PUBLIC, client=_client(handler))


def test_size_is_capped(monkeypatch):
    monkeypatch.setattr(fetch, "MAX_BYTES", 1000)
    page = fetch.fetch("http://1.1.1.1/", PUBLIC,
                       client=_client(lambda req: httpx.Response(200, content=b"x" * 5000)))
    assert len(page.body) == 1000 and page.truncated


def test_too_many_redirects():
    loop = _client(lambda req: httpx.Response(302, headers={"location": "http://1.1.1.1/again"}))
    with pytest.raises(FetchError, match="redirects"):
        fetch.fetch("http://1.1.1.1/", PUBLIC, client=loop)


def test_fetch_url_saves_into_the_box_and_uses_the_task_sites(monkeypatch):
    page = fetch.Page("https://site.test/", 200, "text/html", b"<h1>hi</h1>", False)
    seen = {}
    monkeypatch.setattr(fetch, "fetch", lambda url, allowed: seen.setdefault("allowed", allowed) and page)
    ws = workspace.create(allowed_sites=["site.test"])
    try:
        res = workspace.call(ws, "fetch_url", {"url": "https://site.test/", "path": "p/page.html"})
        assert "HTTP 200" in res["stdout"] and seen["allowed"] == ("site.test",)
        assert workspace.read_file(ws, "p/page.html")["stdout"] == "<h1>hi</h1>"
        with pytest.raises(workspace.ToolError):
            workspace.call(ws, "fetch_url", {"url": "https://site.test/", "path": "../x"})
    finally:
        workspace.close(ws)

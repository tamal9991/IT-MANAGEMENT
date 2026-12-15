"""The sandbox's only door to the internet: the backend downloads a URL and hands the bytes to the box.

Code inside the container still has no network. This GET-only fetcher:
- allows only sites named in the user's own task (as http(s) URLs) or in FETCH_ALLOWED_DOMAINS, so injected
  text in a page or input cannot send data to an attacker's site (checked before any DNS lookup);
- parses the URL once with httpx and checks exactly the host that will be contacted, then connects to the
  checked IP itself (no second DNS lookup: no rebinding or IDNA tricks), with TLS still verified for the name;
- refuses anything that is not a public internet address (localhost, LAN, cloud metadata, Docker host);
- re-checks every redirect, caps size and total time, sends no cookies, ignores proxy settings.
"""
import ipaddress
import re
import socket
import time
from dataclasses import dataclass
from urllib.parse import urljoin

import httpx

from app import config

MAX_BYTES = 2_000_000
TIMEOUT = 15            # per connect/read
TOTAL_DEADLINE = 30     # whole download, so a slow-drip server cannot hold a run slot
MAX_REDIRECTS = 3
USER_AGENT = "IT-Management-agent/1.0"  # generic: identifies the app, never the user
URL_IN_TEXT = re.compile(r"https?://[^\s\"'<>()\[\]{}]+", re.I)


class FetchError(ValueError):
    """The URL is not allowed or the download failed."""


@dataclass(frozen=True)
class Page:
    url: str
    status: int
    content_type: str
    body: bytes
    truncated: bool


def hosts_in(text: str) -> list[str]:
    """Hosts of the http(s) URLs the user wrote in a task: the sites this task may fetch."""
    hosts = set()
    for raw in URL_IN_TEXT.findall(text or ""):
        try:
            hosts.add(httpx.URL(raw.rstrip(".,;:!?")).raw_host.decode("ascii").lower())
        except (httpx.InvalidURL, UnicodeError):
            continue
    return sorted(h for h in hosts if h)


def _allowed(host: str, extra: tuple[str, ...] | list[str]) -> bool:
    domains = [*config.FETCH_ALLOWED_DOMAINS, *extra]
    return "*" in domains or any(host == d or host.endswith("." + d) for d in domains)


def _public_ip(host: str, port: int) -> str:
    """Resolve once; every address must be public. Returns the address to connect to."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise FetchError(f"could not resolve {host}") from e
    ips = [ipaddress.ip_address(info[4][0].split("%")[0]) for info in infos]
    for ip in ips:
        if not ip.is_global:  # loopback, private LAN, link-local (cloud metadata), CGNAT, reserved
            raise FetchError(f"{host} points to a private address ({ip}); only public sites are allowed")
    return str(ips[0])


def check_url(url: str, allowed: tuple[str, ...] | list[str] = ()) -> tuple[httpx.URL, str]:
    """Validate `url`; return (parsed URL, public IP to connect to). Raises FetchError."""
    if not isinstance(url, str) or len(url) > 2000:
        raise FetchError("url must be a string under 2000 characters")
    try:
        u = httpx.URL(url.strip())
        host = u.raw_host.decode("ascii").lower()  # exactly what httpx would contact (IDNA-encoded)
    except (httpx.InvalidURL, UnicodeError) as e:
        raise FetchError(f"not a valid URL: {e}") from e
    if u.scheme not in ("http", "https"):
        raise FetchError("only http and https URLs are allowed")
    if not host:
        raise FetchError("url has no host")
    if u.userinfo:
        raise FetchError("URLs with credentials are not allowed")
    if not _allowed(host, allowed):  # before DNS, so a refused host is never even looked up
        raise FetchError(f"{host} is not allowed: only sites named in the task (as a full URL) "
                         "or in FETCH_ALLOWED_DOMAINS can be fetched")
    return u, _public_ip(host, u.port or (443 if u.scheme == "https" else 80))


def fetch(url: str, allowed: tuple[str, ...] | list[str] = (), client: httpx.Client | None = None) -> Page:
    """GET `url`, following up to MAX_REDIRECTS redirects, each one checked again."""
    own = client is None
    client = client or httpx.Client(timeout=TIMEOUT, follow_redirects=False, trust_env=False,
                                    headers={"User-Agent": USER_AGENT})
    deadline = time.monotonic() + TOTAL_DEADLINE
    try:
        for _ in range(MAX_REDIRECTS + 1):
            u, ip = check_url(url, allowed)
            host = u.raw_host.decode("ascii")
            pinned = u.copy_with(host=ip)  # connect to the IP we checked, not a fresh DNS answer
            headers = {"Host": u.netloc.decode("ascii")}
            extensions = {"sni_hostname": host} if u.scheme == "https" else {}  # TLS still checks the name
            with client.stream("GET", pinned, headers=headers, extensions=extensions) as r:
                if r.is_redirect and "location" in r.headers:
                    url = urljoin(str(u), r.headers["location"])
                    continue
                body, truncated = bytearray(), False
                for chunk in r.iter_bytes():
                    if time.monotonic() > deadline:
                        raise FetchError(f"download took longer than {TOTAL_DEADLINE}s")
                    room = MAX_BYTES - len(body)
                    body += chunk[:room]
                    if len(chunk) > room:
                        truncated = True
                        break
                return Page(str(u), r.status_code, r.headers.get("content-type", ""), bytes(body), truncated)
        raise FetchError(f"more than {MAX_REDIRECTS} redirects")
    except httpx.HTTPError as e:
        raise FetchError(f"download failed: {type(e).__name__}") from e
    finally:
        if own:
            client.close()

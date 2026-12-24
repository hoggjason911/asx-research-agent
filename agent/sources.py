"""Getting text out of web pages, PDFs and saved files."""
import io
import ipaddress
import urllib.error
import urllib.request
import urllib.robotparser
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from pypdf import PdfReader

from . import config


class SourceError(Exception):
    """Something couldn't be read. The message goes back to Claude so it can try another way."""


@dataclass
class Source:
    id: str        # "S1", "S2" and so on. Claude uses this to say where a fact came from.
    title: str
    location: str  # a web address or a file name
    text: str
    links: dict[str, str] = field(default_factory=dict)   # the words of each link on a page, and where it goes


# ---------- which addresses are allowed ----------

def host_of(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().rstrip(".")


def is_blocked(url: str) -> bool:
    host = host_of(url)
    return any(host == d or host.endswith("." + d) for d in config.BLOCKED_DOMAINS)


def check_url(url: str) -> None:
    parts = urlsplit(url)
    host = host_of(url)
    if parts.scheme not in ("http", "https") or not host:
        raise SourceError("That isn't a web address.")
    if is_blocked(url):
        raise SourceError(f"{host} is on the blocked list in config.py. Use another source.")
    # Only public websites: no "localhost", no bare names, no raw IP addresses.
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if "." in host and not host.endswith((".local", ".internal", ".localhost")):
            return
    raise SourceError("Only public websites can be opened.")


class CheckedRedirects(urllib.request.HTTPRedirectHandler):
    """A page can forward you somewhere else, so check every hop as well."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url: str, timeout: int = 20):
    agent = config.USER_AGENT
    if config.SEC_CONTACT and (host_of(url) == "sec.gov" or host_of(url).endswith(".sec.gov")):
        agent += " " + config.SEC_CONTACT
    request = urllib.request.Request(url, headers={"User-Agent": agent})
    return urllib.request.build_opener(CheckedRedirects).open(request, timeout=timeout)


_robots_cache: dict[str, urllib.robotparser.RobotFileParser] = {}


def allowed_by_robots(url: str) -> bool:
    """robots.txt is where a site says which pages automated tools may read."""
    parts = urlsplit(url)
    root = f"{parts.scheme}://{parts.netloc}"
    if root not in _robots_cache:
        rules = urllib.robotparser.RobotFileParser()
        rules.turned_away = False
        try:
            with _open(root + "/robots.txt", timeout=10) as reply:
                rules.parse(reply.read(500_000).decode("utf-8", "replace").splitlines())
        except urllib.error.HTTPError as error:
            if error.code in (401, 403) or error.code >= 500:
                rules.disallow_all = rules.turned_away = True   # won't even show its rules: stay out
            else:
                rules.allow_all = True      # no robots.txt means no rules
        except OSError as error:
            raise SourceError(f"Couldn't reach {parts.netloc} ({type(error).__name__}). Use another source.") from error
        _robots_cache[root] = rules
    return _robots_cache[root].can_fetch(config.USER_AGENT, url)


# ---------- turning things into plain text ----------

class _TextFromHTML(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template", "nav", "footer"}
    BREAK = {"p", "div", "li", "tr", "br", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "table"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.title = ""
        self._skipping: list[str] = []
        self._in_title = False
        self.links: list[tuple[str, str]] = []
        self._link: tuple[str, list[str]] | None = None

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skipping.append(tag)
        elif tag == "title":
            self._in_title = True
        elif tag == "a":
            self._link = (dict(attrs).get("href") or "", [])
        elif tag in self.BREAK:
            self.out.append("\n")
        elif tag in ("td", "th"):
            self.out.append(" | ")

    def handle_endtag(self, tag):
        if self._skipping and tag == self._skipping[-1]:
            self._skipping.pop()
        elif tag == "title":
            self._in_title = False
        elif tag == "a" and self._link:
            self.links.append((" ".join("".join(self._link[1]).split()), self._link[0]))
            self._link = None
        elif tag in self.BREAK:
            self.out.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skipping:
            self.out.append(data)
            if self._link:
                self._link[1].append(data)


def _tidy(text: str) -> str:
    lines = (" ".join(line.split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def text_from_html(html: str) -> tuple[str, str]:
    return read_html(html)[:2]


def read_html(html: str, url: str = "") -> tuple[str, str, dict[str, str]]:
    """Returns (title, text, links to other pages)."""
    parser = _TextFromHTML()
    parser.feed(html)
    parser.close()
    links = {}
    for words, href in parser.links:
        try:
            target = urljoin(url, href)
            if words and url and href and same_page(target) != same_page(url) and target.startswith("http"):
                links[words] = target
        except ValueError:      # a broken address
            continue
    return " ".join(parser.title.split()), _tidy("".join(parser.out)), links


def same_page(url: str) -> str:
    """The part of an address that says which page it is, so #share and ?utm= don't count."""
    parts = urlsplit(url)
    return (parts.hostname or "").removeprefix("www.") + parts.path.rstrip("/")


def text_from_pdf(data: bytes) -> str:
    try:
        return _tidy("\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages[:config.MAX_PDF_PAGES]))
    except Exception as error:  # pypdf raises many kinds of error on a damaged file
        raise SourceError(f"That PDF couldn't be read ({type(error).__name__}).") from error


def fetch_page(url: str) -> tuple[str, str, dict[str, str]]:
    """Download one page or PDF. Returns (title, text, links to other pages)."""
    check_url(url)
    links = {}
    if not allowed_by_robots(url):
        parts = urlsplit(url)
        if _robots_cache[f"{parts.scheme}://{parts.netloc}"].turned_away:
            raise SourceError(f"{parts.netloc} turns this agent away, so none of its pages can be read. "
                              "Look for the same release on another site.")
        raise SourceError("That site asks automated tools not to read this page. Use another source.")
    try:
        with _open(url) as reply:
            data = reply.read(config.MAX_DOWNLOAD_BYTES + 1)
            kind = reply.headers.get_content_type()
            charset = reply.headers.get_content_charset() or "utf-8"
    except urllib.error.HTTPError as error:
        raise SourceError(f"The site answered with error {error.code}. Use another source.") from error
    except (OSError, ValueError) as error:
        raise SourceError(f"The page didn't load ({type(error).__name__}).") from error
    if len(data) > config.MAX_DOWNLOAD_BYTES:
        raise SourceError("That file is too big.")

    if kind == "application/pdf" or data.startswith(b"%PDF"):
        title, text = "", text_from_pdf(data)
    elif kind in ("text/html", "application/xhtml+xml"):
        try:
            html = data.decode(charset, "replace")
        except LookupError:
            html = data.decode("utf-8", "replace")
        title, text, links = read_html(html, url)
    elif kind == "text/plain":
        title, text = "", _tidy(data.decode("utf-8", "replace"))
    else:
        raise SourceError(f"That's a {kind} file, which this agent can't read.")
    if len(text) < 200:
        raise SourceError("The page has almost no text. It may need a login or JavaScript.")
    return title or url, text, links


READABLE = {".txt", ".md", ".pdf", ".html", ".htm"}


def list_inbox(folder: Path) -> list[str]:
    if not folder.is_dir():
        return []
    return sorted(
        p.name for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in READABLE and p.name.lower() != "readme.md"
    )


def read_inbox_file(folder: Path, name: str) -> tuple[str, str]:
    # Only names from the list work, so Claude can't ask for "../../secrets.txt".
    if name not in list_inbox(folder):
        raise SourceError("There's no file with that name. Call list_saved_files first.")
    path = folder / name
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        title, text = name, text_from_pdf(path.read_bytes())
    elif suffix in (".html", ".htm"):
        title, text = text_from_html(path.read_text("utf-8", "replace"))
    else:
        title, text = name, _tidy(path.read_text("utf-8", "replace"))
    if not text:
        raise SourceError("That file has no text in it. It may be a scanned picture.")
    return title or name, text

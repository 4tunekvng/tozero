"""Read a cited page as plain text, and look for words and numbers in it."""

import io
import ipaddress
import re
import socket
import unicodedata
import urllib.request
from html.parser import HTMLParser
from urllib.parse import urlsplit

MAX_BYTES = 25_000_000
SCALE = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "bn": 1e9, "trillion": 1e12}


class Refused(ValueError):
    """The work breaks a rule. The message is shown to the agent that sent it."""


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        self.skip += tag in ("script", "style", "noscript")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def tidy(text: str) -> str:
    """One spelling for spaces, quotes and dashes, so a true quote still matches."""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = text.translate({0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"', 0xAD: None})
    text = re.sub(r"[\u2010-\u2015\u2212]", "-", text)
    return re.sub(r"\s+", " ", text).strip()


def written_numbers(text: str) -> list[tuple[set[float], set[float]]]:
    """Each number in the text as (what the digits say, what they mean).

    "8.7 million" says 8.7 and means 8,700,000. A number can have two readings, because
    31,5 is how many countries write 31.5.
    """
    text, found = tidy(text), []
    for m in re.finditer(r"\d+(?:[., ]\d+)*", text):
        raw, says = m.group(), set()
        if re.fullmatch(r"\d{1,3}([, ]\d{3})*(\.\d+)?|\d+(\.\d+)?", raw):
            says.add(float(re.sub(r"[, ]", "", raw)))
        if re.fullmatch(r"\d+,\d{1,2}", raw):
            says.add(float(raw.replace(",", ".")))
        if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", raw):
            says.add(float(raw.replace(".", "").replace(",", ".")))
        if not says:  # "12.5 2023" and the like: read the pieces one by one
            for piece in re.findall(r"\d+(?:\.\d+)?", raw):
                found.append(({float(piece)}, {float(piece)}))
            continue
        word = re.match(r" ?(thousand|million|billion|trillion|bn)\b", text[m.end() :])
        by = SCALE[word.group(1)] if word else 1
        found.append((says, {round(n * by, 6) for n in says}))
    return found


def numbers(text: str) -> set[float]:
    """Every number in the text, both as written and as meant."""
    return {n for says, means in written_numbers(text) for n in says | means}


def _public(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.port not in (None, 443):
        raise Refused("the source must be an ordinary https address")
    try:
        infos = socket.getaddrinfo(parts.hostname, 443)
    except OSError:
        raise Refused(f"no such site: {parts.hostname}") from None
    if any(not ipaddress.ip_address(i[4][0]).is_global for i in infos):
        raise Refused("the source must be on the public internet")


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _public(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def read_page(url: str) -> str:
    """The page's text. A page that cannot be read is not evidence, so it is refused."""
    _public(url)
    request = urllib.request.Request(url, headers={"user-agent": "tozero-checker/0.1"})
    try:
        with urllib.request.build_opener(_SafeRedirect).open(request, timeout=60) as r:
            raw, kind = r.read(MAX_BYTES + 1), r.headers.get_content_type()
            charset = r.headers.get_content_charset() or "utf-8"
    except OSError as e:
        raise Refused(f"the source did not open: {e}") from None
    if len(raw) > MAX_BYTES:
        raise Refused("the source is larger than 25 MB")
    if kind == "application/pdf" or raw[:5] == b"%PDF-":
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError

        try:
            return "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(raw)).pages)
        except (PyPdfError, ValueError, KeyError) as e:
            raise Refused(f"the PDF could not be read: {e}") from None
    text = raw.decode(charset, "replace")
    if "html" in kind:
        parser = _Text()
        parser.feed(text)
        text = " ".join(parser.parts)
    return text

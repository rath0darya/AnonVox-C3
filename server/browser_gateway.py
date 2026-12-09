"""AnonVox C3 legacy web gateway.

The phone talks plain HTTP to this service. The gateway fetches public HTTP(S)
origins with modern server-side TLS, strips active content, and returns compact
HTML 3.2-era markup. It is a text-first compatibility browser, not a JS engine.
"""
import html
import http.client
import ipaddress
import socket
import ssl
from html.parser import HTMLParser
from urllib.parse import urlencode, urljoin, urlsplit, urlunsplit

from fastapi import HTTPException, Query
from fastapi.responses import HTMLResponse, PlainTextResponse

from app import app

MAX_BYTES = 1_500_000
TIMEOUT = 12
REDIRECTS = 5
UA = "AnonVoxC3Gateway/1.0 (+legacy text browser)"
TLS = ssl.create_default_context()


def _public_target(url):
    p = urlsplit(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise HTTPException(400, "Only absolute HTTP and HTTPS URLs are supported.")
    if p.username or p.password:
        raise HTTPException(400, "Credentials in URLs are not supported.")
    host = p.hostname.rstrip(".")
    if host.lower() in ("localhost",) or host.lower().endswith(".localhost"):
        raise HTTPException(403, "Local destinations are blocked.")
    try:
        literal = ipaddress.ip_address(host)
        addresses = [literal]
    except ValueError:
        try:
            records = socket.getaddrinfo(host, p.port or (443 if p.scheme == "https" else 80),
                                         type=socket.SOCK_STREAM)
            addresses = list({ipaddress.ip_address(r[4][0]) for r in records})
        except socket.gaierror:
            raise HTTPException(502, "Destination DNS lookup failed.")
    if not addresses or any(not a.is_global for a in addresses):
        raise HTTPException(403, "Private, local, and reserved network destinations are blocked.")
    return p, host, str(addresses[0])


class _PinnedHTTP(http.client.HTTPConnection):
    def __init__(self, host, ip, port, timeout):
        super().__init__(host, port=port, timeout=timeout)
        self.ip = ip
    def connect(self):
        self.sock = socket.create_connection((self.ip, self.port), self.timeout)


class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, ip, port, timeout):
        super().__init__(host, port=port, timeout=timeout, context=TLS)
        self.ip = ip
    def connect(self):
        raw = socket.create_connection((self.ip, self.port), self.timeout)
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host)


def _fetch(url):
    current = url
    for _ in range(REDIRECTS + 1):
        p, host, ip = _public_target(current)
        port = p.port or (443 if p.scheme == "https" else 80)
        path = p.path or "/"
        if p.query:
            path += "?" + p.query
        conn_cls = _PinnedHTTPS if p.scheme == "https" else _PinnedHTTP
        conn = conn_cls(host, ip, port, TIMEOUT)
        try:
            conn.request("GET", path, headers={
                "Host": host if p.port is None else host + ":" + str(port),
                "User-Agent": UA,
                "Accept": "text/html,text/plain,application/xhtml+xml;q=0.9,*/*;q=0.2",
                "Accept-Encoding": "identity",
                "Connection": "close",
            })
            res = conn.getresponse()
            if res.status in (301, 302, 303, 307, 308):
                location = res.getheader("Location")
                if not location:
                    raise HTTPException(502, "Redirect did not include a destination.")
                current = urljoin(current, location)
                continue
            if res.status < 200 or res.status >= 300:
                raise HTTPException(502, "Destination returned HTTP " + str(res.status))
            ctype = (res.getheader("Content-Type") or "").lower()
            if not ("text/html" in ctype or "application/xhtml+xml" in ctype
                    or "text/plain" in ctype or ctype.startswith("text/")):
                raise HTTPException(415, "This destination returned a non-text file.")
            body = res.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise HTTPException(413, "Page is larger than the 1.5 MB gateway limit.")
            charset = "utf-8"
            for part in ctype.split(";")[1:]:
                if "charset=" in part:
                    charset = part.split("=", 1)[1].strip(" \"'")
            try:
                text = body.decode(charset, "replace")
            except LookupError:
                text = body.decode("utf-8", "replace")
            return current, ctype, text
        except HTTPException:
            raise
        except (OSError, ssl.SSLError, http.client.HTTPException) as exc:
            raise HTTPException(502, "Could not fetch destination: " + type(exc).__name__)
        finally:
            conn.close()
    raise HTTPException(502, "Too many redirects.")


def _gateway_link(base, target):
    absolute = urljoin(base, target)
    p = urlsplit(absolute)
    if p.scheme not in ("http", "https"):
        return None
    return "/browse?" + urlencode({"url": absolute})


class _LegacyHTML(HTMLParser):
    BLOCK = {"p", "div", "br", "hr", "li", "tr", "h1", "h2", "h3", "h4",
             "section", "article", "header", "footer", "blockquote"}
    DROP = {"script", "style", "iframe", "frame", "frameset", "object", "embed",
            "svg", "canvas", "video", "audio", "form", "input", "button",
            "textarea", "select", "link", "meta", "noscript"}
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base = base
        self.out = []
        self.drop = 0
        self.links = 0
    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in self.DROP:
            # These HTML elements are void elements and have no closing tag.
            if tag not in {"meta", "link", "input", "embed"}:
                self.drop += 1
            return
        if self.drop:
            return
        a = dict(attrs)
        if tag == "a" and a.get("href") and self.links < 100:
            link = _gateway_link(self.base, a["href"])
            if link:
                self.out.append('<a href="' + html.escape(link, quote=True) + '">')
                self.links += 1
                return
        if tag in self.BLOCK:
            self.out.append("<br>")
        if tag in ("b", "strong"): self.out.append("<b>")
        elif tag in ("i", "em"): self.out.append("<i>")
        elif tag == "a" and self.links < 100:
            self.out.append("<a>")
    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in self.DROP:
            if self.drop: self.drop -= 1
            return
        if self.drop: return
        if tag in self.BLOCK: self.out.append("<br>")
        if tag in ("b", "strong"): self.out.append("</b>")
        elif tag in ("i", "em"): self.out.append("</i>")
        elif tag == "a": self.out.append("</a>")
    def handle_data(self, data):
        if not self.drop:
            self.out.append(html.escape(data))
    def render(self, text):
        self.feed(text)
        return "".join(self.out)


@app.get("/browse", response_class=HTMLResponse)
def browse(url: str = Query(..., min_length=8, max_length=2048)):
    final_url, ctype, content = _fetch(url)
    if "text/plain" in ctype:
        body = "<pre>" + html.escape(content) + "</pre>"
        title = final_url
    else:
        parser = _LegacyHTML(final_url)
        body = parser.render(content)
        title = final_url
    page = """<!DOCTYPE html PUBLIC "-//W3C//DTD HTML 3.2 Final//EN">
<html><head><title>AnonVox C3</title>
<meta http-equiv="Content-Type" content="text/html; charset=UTF-8"></head>
<body bgcolor="#ffffff" text="#111111" link="#003399" vlink="#663399">
<table width="100%" cellpadding="2" cellspacing="0" bgcolor="#102332">
<tr><td><font color="#55e6d0"><b>ANONVOX C3</b></font></td></tr></table>
<form method="get" action="/browse">
<input type="text" name="url" size="27" value="%s">
<input type="submit" value="GO"></form>
<hr>%s<hr><small>Text compatibility mode | JavaScript and active content disabled</small>
</body></html>""" % (html.escape(final_url, quote=True), body)
    return HTMLResponse(page, headers={"Cache-Control": "no-store"})


@app.get("/gateway", response_class=HTMLResponse)
def gateway_home():
    return HTMLResponse("""<!DOCTYPE html PUBLIC "-//W3C//DTD HTML 3.2 Final//EN">
<html><head><title>AnonVox C3 Gateway</title></head>
<body bgcolor="#101923" text="#ffffff">
<h2><font color="#55e6d0">ANONVOX C3</font></h2>
<p>Legacy web gateway for Nokia C3-00 (320x240).</p>
<form action="/browse" method="get">
<input type="text" name="url" size="27" value="https://example.com">
<input type="submit" value="GO">
</form>
<p>Enter a public website address. The gateway fetches HTTPS using server-side TLS and returns simplified HTML.</p>
<p><a href="/health">Service status</a> | <a href="/formats">Formats</a></p>
</body></html>""")

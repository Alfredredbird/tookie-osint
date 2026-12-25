import difflib
import html
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from urllib.parse import unquote, urlparse

try:
    import websocket
except ImportError:  # Selenium normally installs websocket-client.
    websocket = None

from colorama import Fore, Style
from selenium import webdriver
from selenium.webdriver.common.by import By
from urllib3.exceptions import ReadTimeoutError
from urllib3.exceptions import HTTPError as Urllib3HTTPError
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.common.exceptions import TimeoutException
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


def _color_enabled(stream=None):
    stream = stream if stream is not None else sys.stdout
    try:
        env = os.environ
        if env.get("NO_COLOR") is not None:
            return False
        if env.get("TERM") == "dumb":
            return False
        return bool(stream.isatty())
    except Exception:
        return False


driver = None
_proxy = None
_thread_local = threading.local()
_drivers = []
_drivers_lock = threading.Lock()

# Set by the SIGINT handler in modules.modules. Every worker and the
# stability wait poll this event, so one Ctrl+C stops a parallel scan
# instead of only flipping a flag that nothing reads.
shutdown_event = threading.Event()

# Accuracy fix for the webscraper path (control-username comparison).

# A username nobody can own. The deterministic value is not secret; it only has
# to be long and random-looking enough that no site can have it registered.
CONTROL_USER = "zqx9k7m2w4p8t3v6"


def _chrome_user_agent():
    if sys.platform == "darwin":
        return "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"
    if sys.platform.startswith("win"):
        return "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"
    return "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"


# Headless Chrome advertises "HeadlessChrome" in its UA, which anti-bot walls
# (Qrator on Osta/BabyBlog, Cloudflare on Okidoki) reject before rendering.
CHROME_USER_AGENT = _chrome_user_agent()

# Sites whose anti-bot challenge rejects ChromeDriver but passes a plain
# headless Chrome. The challenge cookie is fetched in a direct Chrome and
# injected into the worker driver before the first navigation.
_WARMUP_SITES = {
    "babyblog.ru": {
        "url": "https://www.babyblog.ru/",
        "cookies": ("qrator_jsid2",),
    },
}

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SITES_FILE = os.path.join(_BASE_DIR, "sites", "sites.json")
_MARKERS_FILE = os.path.join(_BASE_DIR, "sites", "markers.json")
_FIELDS_FILE = os.path.join(_BASE_DIR, "sites", "fields.json")


def _load_json_data(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _load_marker_list(markers, key):
    value = markers.get(key, []) if isinstance(markers, dict) else []
    if not isinstance(value, list):
        return ()
    return tuple(str(item) for item in value if isinstance(item, str))


# Page-classification markers live in sites/markers.json so new walls,
# Chrome errors and 404 wordings can be added without editing Python.
_MARKERS_DATA = _load_json_data(_MARKERS_FILE, {})
BLOCKED_MARKERS = _load_marker_list(_MARKERS_DATA, "blocked")
BLOCKED_SOURCE_MARKERS = _load_marker_list(_MARKERS_DATA, "blocked_source")
CHROME_ERROR_MARKERS = _load_marker_list(_MARKERS_DATA, "chrome_error")
NOT_FOUND_TITLE_MARKERS = _load_marker_list(_MARKERS_DATA, "not_found_title")
NOT_FOUND_TEXT_MARKERS = _load_marker_list(_MARKERS_DATA, "not_found_text")
AUTH_TITLE_MARKERS = _load_marker_list(_MARKERS_DATA, "auth_title")
TRANSIENT_DRIVER_ERROR_MARKERS = _load_marker_list(_MARKERS_DATA, "transient_driver_error")


def _load_site_aliases():
    entries = _load_json_data(_SITES_FILE, [])
    aliases = {}
    if not isinstance(entries, list):
        return aliases
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        canonical = entry.get("site", "")
        for alias in entry.get("aliases", []) or []:
            if isinstance(alias, str) and alias and canonical:
                aliases[alias] = canonical
    return aliases


# Aliases for services listed under several URLs live on their canonical
# entry in sites.json (the "aliases" field).
_SITE_ALIASES = _load_site_aliases()


def canonical_site(site_url):
    """Return the canonical checking template for a site alias from sites.json."""
    return _SITE_ALIASES.get(site_url, site_url)


def dedupe_sites(entries):
    """Drop exact duplicates and alias duplicates, keep first occurrence."""
    seen = set()
    result = []
    for entry in entries:
        site_url = entry.get("site", "")
        key = canonical_site(site_url)
        if key in seen:
            continue
        seen.add(key)
        result.append(entry)
    return result


# ---------------------------------------------------------------------------
# Field scraping config (sites/fields.json)
# ---------------------------------------------------------------------------
# Format: {"youtube.com": {"username": {"by": "xpath", "selector": "..."},
#                          "subscribers": {"by": "css", "selector": "...", "attr": "content"}}}

_fields_cache = None
_fields_lock = threading.Lock()

# When True, check_site looks sites up in fields.json itself. scan_webscraper
# sets this from -H so scraping only happens when harvesting was requested.
_auto_fields = True


def set_auto_fields(enabled):
    global _auto_fields
    _auto_fields = bool(enabled)


# -a / --all: when False (default) only hits and scraped data are shown. When
# True, [DNS], [REFUSED], [TIMEOUT] and the negative [-] lines are shown too.
_show_all = False


def set_show_all(enabled):
    global _show_all
    _show_all = bool(enabled)


def _norm_host_key(key):
    key = (key or "").strip().lower()
    if "://" in key:
        key = urlparse(key).hostname or key
    key = key.split("/")[0]
    return key[4:] if key.startswith("www.") else key


def _load_fields():
    """Load sites/fields.json once: {host: {field_name: {by, selector, attr?}}}."""
    global _fields_cache
    with _fields_lock:
        if _fields_cache is not None:
            return _fields_cache
        cache = {}
        if os.path.exists(_FIELDS_FILE):
            try:
                with open(_FIELDS_FILE, "r", encoding="utf-8") as f:
                    raw = json.load(f)
            except (OSError, ValueError) as e:
                # Don't fail silently: a stray comma or missing brace would
                # otherwise just disable scraping with no hint why.
                print(f"[FIELDS] could not parse {_FIELDS_FILE}: {e}", file=sys.stderr)
                raw = {}
            if isinstance(raw, dict):
                for host, cfg in raw.items():
                    if isinstance(cfg, dict) and cfg:
                        cache[_norm_host_key(host)] = cfg
        _fields_cache = cache
        return cache


def fields_for_url(url):
    """Pick the field config for a URL: exact host first, then longest parent domain."""
    fields = _load_fields()
    host = (urlparse(url or "").hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if host in fields:
        return fields[host]
    best = None
    for key in fields:
        if host.endswith("." + key) and (best is None or len(key) > len(best)):
            best = key
    return fields[best] if best else None


def set_driver_proxy(proxy):
    # Chrome takes the proxy as a launch flag, so it has to be set before
    # get_driver() builds the shared driver.
    global _proxy
    _proxy = proxy


def _find_chrome_binary():
    for env_name in ("CHROME_BINARY", "CHROME_PATH"):
        value = os.environ.get(env_name)
        if value and os.path.isfile(value):
            return value
    for path in (
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        os.path.expanduser("~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    ):
        if os.path.isfile(path):
            return path
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        path = shutil.which(name)
        if path:
            return path
    return None


def _free_local_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _warm_title_ready(title, host):
    text = (title or "").strip()
    lower = text.lower()
    if len(text) < 4:
        return False
    if lower in (host, "www." + host) or lower.startswith(host + "/"):
        return False
    if lower.startswith("http 403") or "403 error" in lower:
        return False
    if "just a moment" in lower or "attention required" in lower:
        return False
    return True


def _warm_cookies_for_site(host, timeout=18):
    spec = _WARMUP_SITES.get(host)
    if not spec or websocket is None:
        return []
    binary = _find_chrome_binary()
    if not binary:
        return []
    profile = tempfile.mkdtemp(prefix="tookie-warm-")
    # A fixed free port matters: Chrome with --remote-debugging-port=0 gets
    # a 403 from Qrator on BabyBlog, while a fixed port passes.
    port = _free_local_port()
    args = [
        binary, "--headless=new", "--no-sandbox", "--disable-dev-shm-usage",
        "--disable-gpu", "--no-first-run", "--no-default-browser-check",
        f"--user-data-dir={profile}", f"--remote-debugging-port={port}",
        "--window-size=1920,1080", "--lang=ru-RU",
        f"--user-agent={CHROME_USER_AGENT}",
    ]
    if _proxy:
        args.append(f"--proxy-server={_proxy}")
    args.append(spec["url"])
    try:
        proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        shutil.rmtree(profile, ignore_errors=True)
        return []
    cookies = []
    try:
        deadline = time.time() + timeout
        ws_url = None
        while time.time() < deadline and not shutdown_event.is_set():
            time.sleep(0.4)
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as response:
                    tabs = json.loads(response.read().decode("utf-8"))
            except Exception:
                continue
            pages = [tab for tab in tabs if tab.get("type") == "page" and tab.get("webSocketDebuggerUrl")]
            if not pages:
                continue
            if _warm_title_ready(pages[0].get("title", ""), host):
                ws_url = pages[0]["webSocketDebuggerUrl"]
                break
        if ws_url and not shutdown_event.is_set():
            time.sleep(0.3)
            try:
                ws = websocket.create_connection(ws_url, timeout=5)
                try:
                    ws.send(json.dumps({"id": 1, "method": "Network.getAllCookies"}))
                    message = {}
                    while True:
                        message = json.loads(ws.recv())
                        if message.get("id") == 1:
                            break
                finally:
                    ws.close()
                all_cookies = message.get("result", {}).get("cookies", [])
                cookies = [c for c in all_cookies if host in (c.get("domain") or "")]
                names = {c.get("name") for c in cookies}
                if not all(name in names for name in spec.get("cookies", ())):
                    cookies = []
            except Exception:
                cookies = []
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=4)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        shutil.rmtree(profile, ignore_errors=True)
    return cookies


def _cookie_to_cdp_params(cookie):
    params = {
        "name": cookie.get("name", ""),
        "value": cookie.get("value", ""),
        "domain": cookie.get("domain", ""),
        "path": cookie.get("path", "/"),
        "secure": bool(cookie.get("secure")),
        "httpOnly": bool(cookie.get("httpOnly")),
    }
    same_site = cookie.get("sameSite")
    if same_site in ("Strict", "Lax", "None"):
        params["sameSite"] = same_site
    expires = cookie.get("expiry", cookie.get("expires"))
    if expires is not None:
        try:
            params["expires"] = float(expires)
        except (TypeError, ValueError):
            pass
    return params


def _ensure_warm_site_cookies(drv, host):
    if host not in _WARMUP_SITES:
        return
    warmed = getattr(_thread_local, "warmed_hosts", None)
    if warmed is None:
        warmed = set()
        _thread_local.warmed_hosts = warmed
    if host in warmed or shutdown_event.is_set():
        return
    cookies = _warm_cookies_for_site(host)
    if not cookies:
        return
    try:
        for cookie in cookies:
            drv.execute_cdp_cmd("Network.setCookie", _cookie_to_cdp_params(cookie))
        warmed.add(host)
    except Exception:
        pass


def get_driver():
    global driver
    # One Chrome per thread: parallel -W workers never share a driver.
    existing = getattr(_thread_local, "driver", None)
    if existing is None:
        options = Options()
        if _proxy:
            options.add_argument(f"--proxy-server={_proxy}")
        options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--remote-debugging-port=0")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument(f"--user-agent={CHROME_USER_AGENT}")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option("useAutomationExtension", False)

        drv = webdriver.Chrome(options=options)
        drv.set_page_load_timeout(10)
        with _drivers_lock:
            _drivers.append(drv)
        _thread_local.driver = drv
        _thread_local.warmed_hosts = set()
        driver = drv
        return drv
    return getattr(_thread_local, "driver", driver)


def _normalize(text):
    # Fold curly quotes/apostrophes and dashes to plain forms: stored phrases
    # and rendered text otherwise differ only in typography.
    text = (text or "").replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"').replace("\u2013", "-").replace("\u2014", "-")
    return re.sub(r"\s+", " ", text).strip().lower()


def _nick_pattern(name):
    return re.compile(
        r"(?<![A-Za-z0-9._-])" + re.escape(name) + r"(?![A-Za-z0-9._-])",
        re.IGNORECASE,
    )


def _has_nick(text, name):
    if not text or not name:
        return False
    return bool(_nick_pattern(name).search(text))


def _mask(text, name):
    if not text or not name:
        return text or ""
    # Fixed-length token: slug templates with nicks of different lengths
    # (JSON errors, "<nick> - Site" titles) must compare equal after masking.
    return _nick_pattern(name).sub("[user]", text)


def main_text(page):
    """Visible text of <main> when present, else <body> text.

    A <main> holding only a few words while <body> holds the full page is a
    layout fragment, not the content region: fall back to <body> then, so
    comparisons use the same text mass on both sides.
    """
    main = page.get("main") or ""
    body = page.get("body") or ""
    if len(main) < 200 and len(body) > len(main) * 2:
        return body
    return main or body


def masked_main(page, name):
    return _mask(main_text(page), name)


_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_EMAIL_SKIP_SUFFIXES = (
    "png", "jpg", "jpeg", "gif", "webp", "svg", "css", "js", "mjs", "map",
    "woff", "woff2", "ttf", "eot", "ico", "avif", "mp4", "webm", "json", "xml",
)


def _clean_email(candidate):
    email = html.unescape(candidate or "").strip().strip(".,;:()[]<>\"'").lower()
    if not _EMAIL_RE.fullmatch(email):
        return ""
    local, _, domain = email.partition("@")
    if not local or not domain or ".." in email:
        return ""
    if domain.rsplit(".", 1)[-1] in _EMAIL_SKIP_SUFFIXES:
        return ""
    return email


_EMAIL_STRIP_TAGS = (
    "script", "style", "noscript", "template", "svg", "footer", "header", "nav", "aside",
)
_EMAIL_STRIP_RE = re.compile(r"(?is)<(%s)\b[^>]*>.*?</\1\s*>" % "|".join(_EMAIL_STRIP_TAGS))
_EMAIL_COMMENT_RE = re.compile(r"(?s)<!--.*?-->")
_EMAIL_TAG_RE = re.compile(r"(?s)<[^>]+>")


def _email_content_source(source):
    text = _EMAIL_COMMENT_RE.sub(" ", source or "")
    for _ in range(3):
        reduced = _EMAIL_STRIP_RE.sub(" ", text)
        if reduced == text:
            break
        text = reduced
    return text


def _email_page_host(page):
    parsed = urlparse(page.get("final") or page.get("url") or "")
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def _is_site_email(email, host):
    if not host:
        return False
    domain = email.rsplit("@", 1)[-1].lower()
    return domain == host or domain.endswith("." + host) or host.endswith("." + domain)


def _content_text_from_source(source):
    return html.unescape(_EMAIL_TAG_RE.sub(" ", source))


def extract_emails(page):
    """Public email addresses visible on a found profile page.

    Only the profile content is read: scripts, styles, header/footer/nav and
    aside blocks are stripped, and addresses on the site's own domain
    (support@site, footer help@...) are ignored so platform boilerplate does
    not become a profile email. Asset filenames are skipped as well.
    """
    found = set()
    source = _email_content_source(page.get("source") or "")
    text_parts = [_content_text_from_source(source)]
    main = (page.get("main") or "").strip()
    if main:
        text_parts.append(main)
    visible = html.unescape(" ".join(text_parts))
    host = _email_page_host(page)

    def add(candidate):
        email = _clean_email(candidate)
        if email and not _is_site_email(email, host):
            found.add(email)

    for match in _EMAIL_RE.findall(visible):
        add(match)
    for match in re.findall(r"mailto:([^\"'\s<>?]+)", source, re.IGNORECASE):
        add(unquote(match))
    for encoded in re.findall(r'(?:data-cfemail=["\']|/cdn-cgi/l/email-protection#)([0-9a-fA-F]+)', source):
        try:
            raw = bytes.fromhex(encoded)
        except ValueError:
            continue
        if len(raw) > 1:
            key = raw[0]
            decoded = "".join(chr(byte ^ key) for byte in raw[1:])
            add(decoded)
    return sorted(found)


def masked_main(page, name):
    return _mask(main_text(page), name)


def similarity(a, b):
    """0..1 textual similarity of two already-normalized strings."""
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def is_blocked(page):
    # Block walls dominate the title and the first screen. Generic phrases
    # buried deep in a long profile/footer (e.g. "access denied" in a site
    # footer) must not condemn a real page, so only title + first 600 chars
    # of visible text count for the broad markers.
    title = _normalize(page.get("title", ""))
    lead = _normalize(main_text(page)[:600])
    text = title + " " + lead
    if any(marker in text for marker in BLOCKED_MARKERS):
        return True
    head = _normalize(page.get("source", "")[:8000])
    return any(marker in head for marker in BLOCKED_SOURCE_MARKERS)


def is_chrome_error(page):
    source = _normalize(page.get("source", "")[:5000])
    return any(marker in source for marker in CHROME_ERROR_MARKERS)


def _title_says_not_found(title):
    text = _normalize(title or "")
    return any(marker in text for marker in NOT_FOUND_TITLE_MARKERS)

def _text_says_not_found(text):
    t = _normalize(text or "")
    if _title_says_not_found(t):
        return True
    return any(marker in t for marker in NOT_FOUND_TEXT_MARKERS)

def _title_says_auth(title):
    text = _normalize(title or "")
    return any(marker in text for marker in AUTH_TITLE_MARKERS)

def _core_after_shared_chrome(a, b):
    """Similarity of the middle left after stripping common prefix/suffix.

    Large sites repeat the same nav/footer/consent chrome across all pages;
    raw similarity stays high even when the actual profile differs. Removing
    the longest common prefix and suffix isolates the page-specific part.
    Returns (similarity, len(middle_a), len(middle_b)).
    """
    if not a and not b:
        return 1.0, 0, 0
    if not a or not b:
        return 0.0, len(a), len(b)
    limit = min(len(a), len(b))
    pre = 0
    while pre < limit and a[pre] == b[pre]:
        pre += 1
    max_suf = min(len(a) - pre, len(b) - pre)
    suf = 0
    while suf < max_suf and a[len(a) - 1 - suf] == b[len(b) - 1 - suf]:
        suf += 1
    mid_a = a[pre:len(a) - suf if suf else len(a)]
    mid_b = b[pre:len(b) - suf if suf else len(b)]
    return similarity(mid_a, mid_b), len(mid_a), len(mid_b)


def _page_url_key(url):
    parsed = urlparse(url or "")
    host = (parsed.hostname or "").lower()
    for prefix in ("www.", "m."):
        if host.startswith(prefix):
            host = host[len(prefix):]
            break
    path = unquote(parsed.path or "").rstrip("/")
    return host, path


def _same_page_url(requested, final):
    return bool(requested and final) and _page_url_key(requested) == _page_url_key(final)


def _nick_in_location(url, user):
    if not url or not user:
        return True
    parsed = urlparse(url)
    location = parsed.netloc + parsed.path
    if parsed.query:
        location += "?" + parsed.query
    return _has_nick(unquote(location), user)


def _nick_in_heading(page, user):
    if _has_nick(page.get("title") or "", user):
        return True
    return _has_nick(_normalize(main_text(page)[:500]), user)


def classify_page(user_page, control_page, message, user, control_user=CONTROL_USER):
    """
    Classify a rendered user page against the rendered control page.

    Returns one of: "found", "not_found", "unknown".
    Pure function: no driver, no network. Unit-tested with fixtures.
    """
    if user_page is None or is_chrome_error(user_page) or is_blocked(user_page):
        return "unknown"

    # An explicit 404 / "user not found" title is the site's error page even
    # when its body needs JS or stays empty (LottieFiles served an empty body
    # with title "404 - Page Not Found").
    if _title_says_not_found(user_page.get("title", "")):
        return "not_found"

    err = (message or "").strip()
    err_usable = err.lower() not in ("", "none", "no error message defined")
    user_text = _normalize(main_text(user_page))
    user_source = _normalize(user_page.get("source", ""))

    if _text_says_not_found(user_text):
        return "not_found"

    if err_usable and err.lower() in user_text:
        return "not_found"
    if err_usable and len(user_text) < 4000 and err.lower() in user_source[:200000]:
        # A short rendered page that still carries the exact error phrase in
        # its source is its error page, even outside <main>.
        return "not_found"

    # Short page whose title or visible text carries the stored phrase (in
    # whole or as its longest clause) is the site's error page.
    if err_usable and len(user_text) < 4000:
        phrase = err.lower()
        haystack = user_text + " " + _normalize(user_page.get("title", ""))
        if phrase in haystack or phrase.split(". ")[-1].strip(" .") in haystack:
            return "not_found"

    if control_page is None or is_chrome_error(control_page) or is_blocked(control_page):
        # Without a trustworthy control page there is no safe "found": site
        # error pages routinely put the slug in the title ("<nick> - Site")
        # and in the first text block. Twitch shows exactly that pattern.
        return "unknown"

    control_text = _normalize(main_text(control_page))

    # Both pages carry the same stored error sentence even when chrome
    # (cookie banner, header) rendered differently between the two fetches:
    # that sentence is on the site's error page, not on a profile. Twitch
    # shows the banner only sometimes, which made raw similarity useless.
    if err_usable:
        needle = err.lower().strip(" .")
        if needle and needle in user_text and needle in control_text:
            return "not_found"
        # Curly-quote/apostrophe variants of the stored phrase.
        needle2 = needle.replace("\u2019", "'").replace("\u2018", "'")
        if needle2 and needle2 != needle and needle2 in user_text and needle2 in control_text:
            return "not_found"
    masked_user = _mask(user_text, user)
    masked_control = _mask(control_text, control_user)
    sim = similarity(masked_user, masked_control)
    title_sim = similarity(_mask(_normalize(user_page.get("title", "")), user),
                           _mask(_normalize(control_page.get("title", "")), control_user))

    # Identical non-empty site title on both sides with a similar body: the
    # site served its generic shell (home page, search page, generic error)
    # for both nicks. A real profile whose site uses a static generic title
    # differs in the body (sim well below 0.70) and is not condemned here.
    user_title_norm = _normalize(user_page.get("title", ""))
    control_title_norm = _normalize(control_page.get("title", ""))
    if user_title_norm and user_title_norm == control_title_norm and sim >= 0.70:
        return "not_found"

    # Same rendered shell as the impossible nick: soft-404, login wall,
    # invite-only page, or template built from the URL slug. Very short
    # pages get a stricter bar because one shared sentence can inflate the
    # ratio between two different short pages.
    if masked_user and masked_user == masked_control and title_sim >= 0.90:
        # Byte-identical visible text after masking the nick: same page.
        return "not_found"

    # Real profile behind a large shared site chrome (nav/footer/consent):
    # raw similarity stays high (TradingView 0.93, Instagram 0.84), but the
    # title differs from the control and the text left after stripping the
    # shared prefix/suffix is unmistakably different. Twitch-style slug error
    # templates have equal masked titles, so they never reach this branch.
    if (
        user
        and _has_nick(user_page.get("title", ""), user)
        and not _title_says_not_found(user_page.get("title", ""))
        and not _title_says_auth(user_page.get("title", ""))
        and _nick_in_location(user_page.get("final", ""), user)
        and title_sim < 0.80
        and len(masked_user) >= 80
    ):
        core_sim, mid_user_len, mid_control_len = _core_after_shared_chrome(masked_user, masked_control)
        if mid_user_len >= 40 and mid_control_len >= 20 and core_sim < 0.55:
            return "found"

    if sim >= 0.98 and title_sim >= 0.90 and len(masked_user) >= 80:
        return "not_found"
    if sim >= 0.90 and len(masked_user) >= 200:
        # Long near-identical shell: the small difference is timestamps,
        # ads or rotating recommendations, not a profile.
        return "not_found"

    # Shared long prefix: a cookie/consent banner or site chrome rendered
    # identically in front of a short main block. When the first 400 masked
    # chars match exactly and the shorter side is at least 70% prefix, the
    # difference is chrome, not a profile. Title templates built from the
    # slug ("<nick> - Site" on both sides) do not count as evidence either.
    if len(masked_user) >= 80 and len(masked_control) >= 80:
        prefix = 0
        for a, b in zip(masked_user, masked_control):
            if a != b:
                break
            prefix += 1
        if prefix >= 400 and prefix >= 0.70 * min(len(masked_user), len(masked_control)):
            return "not_found"
        if title_sim >= 0.90 and prefix >= 200:
            return "not_found"

    # One side's visible text contains the other's almost entirely: the
    # difference is chrome (header/footer/consent banner) that rotated
    # between fetches, not a profile.
    if len(masked_user) >= 40 and len(masked_control) >= 40:
        shorter, longer = sorted((masked_user, masked_control), key=len)
        if shorter in longer and len(shorter) / max(len(longer), 1) >= 0.70:
            return "not_found"

    # The site sent us elsewhere and dropped the nick: home/login/support.
    # Only an unmistakable profile heading counts against this.
    if user and not _nick_in_location(user_page.get("final", ""), user):
        if _nick_in_heading(user_page, user) and sim < 0.90:
            return "found"
        return "not_found"

    # Different page from the control. Require it to look like a profile:
    # its own heading carries the nick, or the stored error phrase really is
    # gone and the page is substantially different from the control page.
    # 0.80, not 0.85: the remaining 15-20% between two fetches of the same
    # error shell is chrome rotation (banners, recommendations), as Twitch
    # showed at sim=0.825. A real profile differs far more (github: 0.18).
    if _nick_in_heading(user_page, user) and len(masked_user) >= 80 and sim < 0.80:
        return "found"
    if _nick_in_heading(user_page, user) and err_usable and _normalize(err) not in user_source and sim < 0.80:
        # Heading carries the nick, stored error phrase is really gone, and
        # the page is not the control shell. Short pages (e.g. a one-line
        # profile) still count when the phrase check passes independently.
        return "found"
    if err_usable and _normalize(err) not in user_source and sim < 0.80:
        return "found"
    if not err_usable and sim < 0.70 and _nick_in_location(user_page.get("final", ""), user):
        return "found"
    if _nick_in_location(user_page.get("final", ""), user) and sim < 0.50:
        # Completely different page that kept the nick in its address: for a
        # site with no usable error phrase this is the best evidence there is.
        return "found"
    return "unknown"


def extract_fields(driver, site_config, timeout=6):
    """Scrape every field in site_config from the currently loaded page.

    All fields are polled together under one shared deadline (instead of a
    separate wait per field), empty/hidden matches are skipped, and an
    optional "attr" reads an attribute instead of the visible text.
    Returns {field_name: value or None}.
    """
    by_map = {"css": By.CSS_SELECTOR, "xpath": By.XPATH}
    results = {name: None for name in site_config}
    pending = {
        name: cfg for name, cfg in site_config.items()
        if isinstance(cfg, dict) and cfg.get("by") in by_map and cfg.get("selector")
    }
    deadline = time.time() + timeout
    while pending:
        for name, cfg in list(pending.items()):
            try:
                elements = driver.find_elements(by_map[cfg["by"]], cfg["selector"])
            except WebDriverException as e:
                emit_progress(f"[DEBUG] Bad selector for {name}: {_driver_error_text(e)}")
                pending.pop(name)
                continue
            for el in elements:
                try:
                    attr = cfg.get("attr")
                    value = el.get_attribute(attr) if attr else (el.text or el.get_attribute("textContent"))
                except Exception:
                    continue  # stale element, retry on the next pass
                value = " ".join((value or "").split())
                if value:
                    results[name] = value
                    pending.pop(name)
                    break
        if not pending or shutdown_event.is_set() or time.time() >= deadline:
            break
        time.sleep(0.4)
    return results


def _page_snapshot(delay=None):
    drv = get_driver()
    title = ""
    final = ""
    source = ""
    main = ""
    body = ""
    try:
        title = drv.title or ""
    except Exception:
        pass
    try:
        final = drv.current_url or ""
    except Exception:
        pass
    try:
        source = drv.page_source or ""
    except Exception:
        source = ""
    for tag, key in (("main", "main"), ("body", "body")):
        try:
            els = drv.find_elements(By.TAG_NAME, tag)
            text = els[0].text if els else ""
        except Exception:
            text = ""
        if key == "main":
            main = text or ""
        else:
            body = text or ""
    return {"title": title, "final": final, "source": source, "main": main, "body": body}


LOAD_TIMEOUT_SECONDS = 12


def _is_transient_driver_error(message):
    text = (message or "").lower()
    return any(marker in text for marker in TRANSIENT_DRIVER_ERROR_MARKERS)

def _driver_error_text(message, limit=120):
    text = " ".join(str(message or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _restart_driver():
    close_driver()
    get_driver()


def _host_of(url):
    """Short host label for status lines (never the full URL with nick)."""
    try:
        return urlparse(url or "").hostname or (url or "")
    except Exception:
        return url or ""


def _load(url, delay):
    """Load url, poll for rendered text, return (page, error_kind)."""
    if shutdown_event.is_set():
        return None, "interrupted"
    host = _host_of(url)
    host_key = _site_host_key(url)
    # Each worker thread owns its Chrome (get_driver is thread-local).
    drv = get_driver()
    for attempt in (0, 1):
        if shutdown_event.is_set():
            return None, "interrupted"
        timed_out = False
        try:
            drv.set_page_load_timeout(LOAD_TIMEOUT_SECONDS)
            if host_key in _WARMUP_SITES:
                _ensure_warm_site_cookies(drv, host_key)
                if shutdown_event.is_set():
                    return None, "interrupted"
            drv.get(url)
        except (TimeoutException, ReadTimeoutError):
            if shutdown_event.is_set():
                return None, "interrupted"
            # The page is often already rendered and only trackers keep the
            # load event pending. Stop loading and classify the snapshot
            # instead of discarding the whole site.
            timed_out = True
            try:
                drv.execute_script("window.stop();")
            except Exception:
                pass
        except (WebDriverException, Urllib3HTTPError) as e:
            if shutdown_event.is_set():
                return None, "interrupted"
            msg = str(e)
            short = _driver_error_text(msg)
            if "ERR_NAME_NOT_RESOLVED" in msg:
                return None, "dns"
            if "ERR_CONNECTION_REFUSED" in msg:
                return None, "connection"
            if attempt == 0 and (
                isinstance(e, Urllib3HTTPError) or _is_transient_driver_error(msg)
            ):
                # Long headless Chrome sessions can lose their network stack
                # (ERR_INTERNET_DISCONNECTED on every site) or the chromedriver
                # connection can drop. A fresh driver restores it; retry the
                # same URL once instead of reporting a fake driver failure for
                # the rest of the list.
                emit_progress(f"[DRIVER] {host} - browser error; restarting browser ({short})")
                _restart_driver()
                drv = get_driver()
                continue
            emit_progress(f"[DRIVER] {host} - browser error: {short}")
            return None, "driver"

        # Wait for rendered text to stabilize instead of one fixed sleep: SPA
        # shells swap content a second or two after navigation, and classifying
        # a mid-swap snapshot poisons both the verdict and the control cache.
        # Two equal snapshots 0.7s apart mean the page stopped changing.
        deadline = time.time() + (3 if timed_out else max(delay or 0, 10))
        page = _page_snapshot()
        last_text = _normalize(main_text(page))
        stable_since = time.time() if len(last_text) >= 40 else None
        while time.time() < deadline:
            if shutdown_event.is_set():
                return None, "interrupted"
            time.sleep(0.7)
            if shutdown_event.is_set():
                return None, "interrupted"
            page = _page_snapshot()
            text_now = _normalize(main_text(page))
            if len(text_now) >= 40 and text_now == last_text:
                if stable_since is not None and time.time() - stable_since >= 0.7:
                    break
            else:
                stable_since = time.time() if len(text_now) >= 40 else None
            last_text = text_now

        if shutdown_event.is_set():
            return None, "interrupted"
        if timed_out:
            page["timed_out"] = True
            usable = (
                len(_normalize(main_text(page))) >= 40
                and _same_page_url(url, page.get("final", ""))
            )
            if not usable:
                if shutdown_event.is_set():
                    return None, "interrupted"
                if attempt == 0:
                    if _show_all:
                        emit_progress(f"[TIMEOUT] {host} - page did not load; restarting browser and retrying once")
                    _restart_driver()
                    drv = get_driver()
                    continue
                _restart_driver()
                return None, "timeout"
        return page, ""
    return None, "driver"


# Cache of rendered control pages, keyed by canonical site template.
# Controls are keyed per worker thread in parallel mode so two workers
# never render the same control concurrently; sequential mode still
# benefits from the process-wide cache.
_control_cache = {}
_control_cache_lock = threading.Lock()


def _control_cache_key(site_url):
    return (threading.get_ident(), site_url)


def control_page_for(site_url):
    if shutdown_event.is_set():
        return None
    key = _control_cache_key(site_url)
    with _control_cache_lock:
        if key in _control_cache:
            return _control_cache[key]
    page, _err = _load(site_url + CONTROL_USER, 2)
    if shutdown_event.is_set():
        return None
    with _control_cache_lock:
        _control_cache[key] = page
    return page


_PROGRESS_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_PROGRESS_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def _clean_progress_text(text):
    text = _PROGRESS_ANSI.sub("", text or "")
    return _PROGRESS_CONTROL.sub("", text)


def _clip_progress_text(text, width):
    if width <= 0:
        return ""
    if len(text) <= width:
        return text
    if width <= 3:
        return text[:width]
    return text[: width - 3] + "..."


class _ProgressLine:
    """Single owner of the live progress line on a terminal.

    On a TTY it draws one in-place status line with an ASCII spinner and
    erases it before any result is printed, so only results and errors stay
    on screen. The counter is the number of finished sites (1..total), never
    the order in which tasks were queued. In a redirected log it prints one
    compact line per finished site so the log records where a run stopped.
    """

    FRAMES = ("|", "/", "-", "\\")

    def __init__(self, total, stream=None, tty=None, interval=0.1):
        self.total = total
        self._stream = stream if stream is not None else sys.stdout
        if tty is None:
            try:
                tty = bool(self._stream.isatty()) and os.environ.get("TERM") != "dumb"
            except Exception:
                tty = False
        self._tty = tty
        self._interval = interval
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._thread = None
        self._done = 0
        self._found = 0
        self._active = {}
        self._last_url = ""
        self._base = ""
        self._frame = 0
        self._drawn = False
        self._stopped = False
        if self._tty:
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def _status_text_locked(self, url):
        pct = int(round(100.0 * self._done / self.total)) if self.total else 100
        head = f"[{self._done}/{self.total}] {pct}%"
        if self._found:
            head += f" found {self._found}"
        columns = max(20, shutil.get_terminal_size((80, 20)).columns)
        # Reserve spinner, one space and one margin.
        avail = max(8, columns - len(head) - 3)
        clipped = _clip_progress_text(_clean_progress_text(url), avail)
        return f"{head} {clipped}" if clipped else head

    def _current_url_locked(self):
        if self._active:
            # Most recently started task; with parallel workers the counter
            # above still tells how many finished.
            return next(reversed(self._active.values()))
        return self._last_url

    def _redraw_locked(self):
        if not self._tty:
            return
        self._base = self._status_text_locked(self._current_url_locked())
        try:
            self._frame_draw_locked()
        except Exception:
            pass

    def _frame_draw_locked(self):
        frame = self.FRAMES[self._frame % len(self.FRAMES)]
        self._stream.write(f"\r\x1b[K{frame} {self._base}")
        self._stream.flush()
        self._drawn = True

    def _run(self):
        while not self._stop_event.wait(self._interval):
            with self._lock:
                if self._stopped or not self._base:
                    continue
                self._frame += 1
                try:
                    self._frame_draw_locked()
                except Exception:
                    return

    def _clear_locked(self):
        if self._tty and self._drawn:
            self._stream.write("\r\x1b[K")
            self._stream.flush()
            self._drawn = False

    def active(self, idx, url):
        clean = _clean_progress_text(url)
        with self._lock:
            if self._stopped:
                return
            self._active[idx] = clean
            self._last_url = clean
            self._redraw_locked()

    def done(self, idx, url, found=False):
        clean = _clean_progress_text(url)
        with self._lock:
            if self._stopped:
                return
            self._active.pop(idx, None)
            self._done += 1
            if found:
                self._found += 1
            self._last_url = clean
            if self._tty:
                self._redraw_locked()
            else:
                self._stream.write(f"[{self._done}/{self.total}] {clean}\n")
                self._stream.flush()

    def emit(self, *args, **kwargs):
        with self._lock:
            self._clear_locked()
            kwargs.setdefault("file", self._stream)
            kwargs.setdefault("flush", True)
            print(*args, **kwargs)

    def stop(self):
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=1)
        with self._lock:
            self._stopped = True
            try:
                self._clear_locked()
            except Exception:
                pass


_progress = None


def progress_start(total, stream=None, tty=None):
    global _progress
    progress_stop()
    _progress = _ProgressLine(total, stream=stream, tty=tty)
    return _progress


def progress_active(idx, url):
    if _progress is not None:
        _progress.active(idx, url)


def progress_done(idx, url, found=False):
    if _progress is not None:
        _progress.done(idx, url, found=found)


def progress_stop():
    global _progress
    if _progress is not None:
        current = _progress
        _progress = None
        current.stop()


def emit_progress(*args, **kwargs):
    if _progress is not None:
        _progress.emit(*args, **kwargs)
    else:
        kwargs.setdefault("flush", True)
        print(*args, **kwargs)


def check_site(url, message, field_config=None, allsites=False, delay=2, user=None, site_url=None):
    """
    Render one profile URL and classify it.

    Returns a result dict for "found", a short dict for "unknown", or None
    for "not_found" (unless allsites asks for the negative line).

    When the profile is found, the field config is taken from `field_config`
    if given, otherwise looked up in sites/fields.json by the URL's host, and
    the scraped values are printed right under the found line.
    """
    if user is None:
        # Verbose callers that pass only a URL: recover the nick from the
        # trailing path segment so classification never silently degrades.
        user = url.rstrip("/").rsplit("/", 1)[-1].rsplit("@", 1)[-1]
    if shutdown_event.is_set():
        return {"url": url, "found": False, "status": None, "verdict": "unknown", "reason": "interrupted"}

    page, err_kind = _load(url, delay)
    if shutdown_event.is_set():
        return {"url": url, "found": False, "status": None, "verdict": "unknown", "reason": "interrupted"}
    color = Fore.GREEN if _color_enabled() else ""
    reset = Style.RESET_ALL if color else ""
    if page is None:
        yel = Fore.YELLOW if _color_enabled() else ""
        grey = Fore.LIGHTBLACK_EX if _color_enabled() else ""
        host = _host_of(url)
        if err_kind == "interrupted":
            return {"url": url, "found": False, "status": None, "verdict": "unknown", "reason": "interrupted"}
        if allsites or _show_all:
            if err_kind == "dns":
                emit_progress(f"{grey}[DNS]{reset}     {host} - host not found")
            elif err_kind == "connection":
                emit_progress(f"{yel}[REFUSED]{reset} {host} - connection refused")
            elif err_kind == "timeout":
                emit_progress(f"{yel}[TIMEOUT]{reset} {host} - page still did not load; skipped")
        # driver errors are already printed once in _load with their detail
        return {"url": url, "found": False, "status": None, "verdict": "unknown", "reason": err_kind or "load_error"}

    # Cheap verdicts first: a blocked or plainly-error page needs no second
    # render. Only ambiguous pages pay for the control fetch.
    control_page = None
    verdict = classify_page(page, None, message, user)
    if (
        verdict == "unknown"
        and _normalize(main_text(page))
        and not is_blocked(page)
        and not is_chrome_error(page)
    ):
        control_url_base = site_url or ""
        if control_url_base:
            control_page = control_page_for(control_url_base)
            if shutdown_event.is_set():
                return {"url": url, "found": False, "status": None, "verdict": "unknown", "reason": "interrupted"}
            verdict = classify_page(page, control_page, message, user)

    if shutdown_event.is_set():
        return {"url": url, "found": False, "status": None, "verdict": "unknown", "reason": "interrupted"}

    if verdict == "found":
        tag = f"{Fore.GREEN}+{reset}" if color else "+"
        header = f"[{tag}] {url}"
        result = {"url": url, "found": True, "status": 200, "verdict": "found"}
        emails = extract_emails(page)
        if emails:
            result["emails"] = emails
        if not field_config and _auto_fields:
            # Try the requested host first, then wherever the site sent us
            # (twitter.com -> x.com, m. -> www., vanity redirects, ...).
            field_config = fields_for_url(url) or fields_for_url(page.get("final", ""))
        out = [header]
        if field_config:
            drv = get_driver()
            # Classifying may have loaded the control page in this same
            # browser, so the driver can be sitting on the "nobody" page
            # instead of the profile. Go back to the profile first.
            try:
                current = drv.current_url or ""
            except Exception:
                current = ""
            reloaded_ok = True
            if not _same_page_url(page.get("final") or url, current):
                reloaded, _err = _load(url, delay)
                if reloaded is None:
                    reloaded_ok = False
                    out.append(f"    [FIELDS] could not reload {_host_of(url)} for scraping")
                drv = get_driver()
            if reloaded_ok:
                extracted = extract_fields(drv, field_config)
                cyan = Fore.CYAN if color else ""
                grey = Fore.LIGHTBLACK_EX if color else ""
                got_any = False
                for key, value in extracted.items():
                    if value is not None:
                        got_any = True
                        out.append(f"    {cyan}{key}:{reset} {value}")
                if not got_any:
                    out.append(
                        f"    {grey}[FIELDS] config found for {_host_of(url)} but no selector "
                        f"matched (outdated selector or login wall){reset}"
                    )
                result["data"] = extracted
        # One print call for the whole hit: with parallel workers, printing
        # the header first and the fields seconds later let other threads'
        # lines land in between and made fields look like they belonged to
        # the wrong site.
        emit_progress("\n".join(out))
        return result

    if verdict == "unknown":
        reason = "unclassified"
        if is_chrome_error(page):
            reason = "chrome_error"
        elif is_blocked(page):
            reason = "blocked"
        elif not control_page:
            reason = "no_control"
        return {"url": url, "found": False, "status": None, "verdict": "unknown", "reason": reason}

    if allsites or _show_all:
        tag = f"{Fore.RED}-{reset}" if color else "-"
        emit_progress(f"[{tag}] {url}")
    return None


def _site_host_key(site_url):
    parsed = urlparse(site_url or "")
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host


_host_locks = {}
_host_locks_guard = threading.Lock()


def _host_lock(host_key):
    with _host_locks_guard:
        lock = _host_locks.get(host_key)
        if lock is None:
            lock = threading.Lock()
            _host_locks[host_key] = lock
        return lock


def _check_one(task):
    """Worker entry: check one site under its host lock, own Chrome only."""
    idx, entry, user, delay, field_config = task
    canonical = canonical_site(entry.get("site", ""))
    error_message = entry.get("errorMessage", "No error message defined")
    url = canonical + user
    if shutdown_event.is_set():
        return idx, {"url": url, "found": False, "status": None, "verdict": "unknown", "reason": "interrupted"}
    with _host_lock(_site_host_key(canonical)):
        if shutdown_event.is_set():
            return idx, {"url": url, "found": False, "status": None, "verdict": "unknown", "reason": "interrupted"}
        res = check_site(
            url, error_message, field_config, False, delay,
            user=user, site_url=canonical,
        )
    if res is None:
        if shutdown_event.is_set():
            return idx, {"url": url, "found": False, "status": None, "verdict": "unknown", "reason": "interrupted"}
        return idx, {
            "url": url, "found": False, "status": None,
            "verdict": "not_found", "reason": "not_found",
        }
    if res.get("verdict") == "found":
        res.setdefault("reason", "found")
    return idx, res


def _run_one_site(task):
    idx, entry, user, delay = task
    site_url = entry.get("site", "")
    canonical = canonical_site(site_url)
    error_message = entry.get("errorMessage", "No error message defined")
    url = canonical + user
    domain = canonical.replace("https://", "").replace("http://", "").split("/")[0].removeprefix("www.")
    host = canonical.replace("https://", "").replace("http://", "").split("/")[0]
    return idx, url, domain, host, canonical, error_message


def _worker_init(proxy):
    from modules.webscraper import set_driver_proxy
    set_driver_proxy(proxy)


def _quit_driver_object(driver_obj, timeout=5):
    if driver_obj is None:
        return True
    done = threading.Event()

    def _quit():
        try:
            driver_obj.quit()
        except Exception:
            pass
        finally:
            done.set()

    threading.Thread(target=_quit, daemon=True).start()
    return done.wait(timeout)


def close_driver():
    global driver
    drv = getattr(_thread_local, "driver", driver)
    if drv is None:
        return
    _thread_local.driver = None
    _thread_local.warmed_hosts = set()
    driver = None
    with _drivers_lock:
        if drv in _drivers:
            _drivers.remove(drv)
    _quit_driver_object(drv, timeout=5)


def _process_children_map():
    try:
        out = subprocess.run(
            ["ps", "-axo", "pid=,ppid="],
            capture_output=True, text=True, timeout=2, check=False,
        ).stdout
    except Exception:
        return {}
    children = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        try:
            pid, ppid = int(parts[0]), int(parts[1])
        except ValueError:
            continue
        children.setdefault(ppid, []).append(pid)
    return children


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _terminate_driver_service(drv):
    # Last resort if driver.quit() hangs during a page load: driver.quit()
    # can wait on chromedriver for the whole 12 s page timeout. Kill the
    # whole tree (Chrome, its helpers, then chromedriver) so Ctrl+C never
    # leaves headless Chrome running in the background.
    try:
        service = getattr(drv, "service", None)
        process = getattr(service, "process", None)
        root_pid = getattr(process, "pid", None)
        if root_pid is None:
            return
        tree = [root_pid]
        children = _process_children_map()
        stack = [root_pid]
        descendants = []
        while stack:
            for child in children.get(stack.pop(), []):
                descendants.append(child)
                stack.append(child)
        # Chrome children first, chromedriver last.
        tree = descendants + [root_pid]
        for pid in tree:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
        deadline = time.time() + 0.8
        while time.time() < deadline and any(_pid_alive(p) for p in tree):
            time.sleep(0.05)
        for pid in tree:
            if _pid_alive(pid):
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
    except Exception:
        pass


def close_all_drivers(timeout=5):
    global driver
    with _drivers_lock:
        drivers = list(_drivers)
        _drivers.clear()
    _thread_local.driver = None
    _thread_local.warmed_hosts = set()
    driver = None
    if not drivers:
        return True
    done_events = []
    pairs = []
    for drv in drivers:
        done = threading.Event()

        def _quit(obj=drv, ev=done):
            try:
                obj.quit()
            except Exception:
                pass
            finally:
                ev.set()

        threading.Thread(target=_quit, daemon=True).start()
        done_events.append(done)
        pairs.append((drv, done))
    deadline = time.time() + max(0.1, timeout)
    ok = True
    for drv, ev in pairs:
        remaining = max(0.0, deadline - time.time())
        if not ev.wait(remaining):
            ok = False
            _terminate_driver_service(drv)
    return ok


def close_driver_with_timeout(timeout=5):
    return _quit_driver_object(getattr(_thread_local, "driver", driver), timeout=timeout)
import difflib
import os
import re
import shutil
import sys
import threading
import time
from urllib.parse import unquote, urlparse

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

# Accuracy fix for the webscraper path (control-username comparison).

# A username nobody can own. The deterministic value is not secret; it only has
# to be long and random-looking enough that no site can have it registered.
CONTROL_USER = "zqx9k7m2w4p8t3v6"

# Pages that prove nothing about the account: the site stopped the bot before
# it could show either a profile or its real "no such user" page.
BLOCKED_MARKERS = (
    "just a moment",
    "performing security verification",
    "complete the security check",
    "verify you are human",
    "verify you're human",
    "are you a robot",
    "bot servers are currently overloaded",
    "request blocked",
    "this page isn\u2019t working",
    "this page isn't working",
    "access to x.com was denied",
    "http error 400",
    "http error 403",
    "access denied",
    "you don't have permission to access",
    "you don\u2019t have permission to access",
    "that request didn't go through",
    "enter the characters seen in the image",
    "client challenge",
)

# Chrome error pages have no account information at all.
CHROME_ERROR_MARKERS = (
    "err_internet_disconnected",
    "err_name_not_resolved",
    "err_connection_refused",
    "err_connection_timed_out",
    "err_timed_out",
    "this site can\u2019t be reached",
    "this site can't be reached",
)

# Canonical profile entry for services listed several times in sites.json.
# Only host+path templates can be aliased safely; query templates (Roblox,
# Play Store developer pages) are never merged.
_ALIASES = {
    "https://www.x.com/": "https://x.com/",
    "https://www.twitter.com/": "https://x.com/",
    "https://twitter.com/": "https://x.com/",
    "https://www.twitch.tv/": "https://www.twitch.tv/",
    "https://m.twitch.tv/": "https://www.twitch.tv/",
}


def canonical_site(site_url):
    """Return the canonical checking template for known alias services."""
    return _ALIASES.get(site_url, site_url)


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


def set_driver_proxy(proxy):
    # Chrome takes the proxy as a launch flag, so it has to be set before
    # get_driver() builds the shared driver.
    global _proxy
    _proxy = proxy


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
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option("useAutomationExtension", False)

        drv = webdriver.Chrome(options=options)
        drv.set_page_load_timeout(10)
        with _drivers_lock:
            _drivers.append(drv)
        _thread_local.driver = drv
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
    return any(marker in head for marker in ("just a moment", "performing security verification", "client challenge"))


def is_chrome_error(page):
    source = _normalize(page.get("source", "")[:5000])
    return any(marker in source for marker in CHROME_ERROR_MARKERS)


def _title_says_not_found(title):
    text = _normalize(title or "")
    return any(
        marker in text
        for marker in (
            "page not found",
            "page cannot be found",
            "page could not be found",
            "page isn't available",
            "user not found",
            "profile not found",
            "account not found",
            "unknown profile",
            "profile isn't available",
            "profile is not available",
            "doesn't exist",
            "does not exist",
            "no such user",
            "not found (#404)",
            "error 404",
            "404 error",
            "404 not found",
            "couldn't find this account",
            "couldn't find that page",
            "couldn't find the page",
            "channel not found",
            "page is gone",
            "page has gone",
            "this page doesn't exist",
            "this page does not exist",
            # RU / UA / DE / FR / ES / IT / PT / CZ / PL error titles
            "страница не найдена",
            "пользователь не найден",
            "профиль не найден",
            "аккаунт не найден",
            "не существует",
            "ошибка 404",
            "сторінка не знайдена",
            "seite nicht gefunden",
            "benutzer nicht gefunden",
            "profil nicht gefunden",
            "existiert nicht",
            "fehler 404",
            "page introuvable",
            "utilisateur introuvable",
            "profil introuvable",
            "n'existe pas",
            "erreur 404",
            "página no encontrada",
            "pagina no encontrada",
            "usuario no encontrado",
            "perfil no encontrado",
            "no existe",
            "error 404",
            "pagina non trovata",
            "utente non trovato",
            "profilo non trovato",
            "non esiste",
            "página não encontrada",
            "usuário não encontrado",
            "perfil não encontrado",
            "não existe",
            "stránka nenalezena",
            "stránka nebyla nalezena",
            "uživatel nenalezen",
            "neexistuje",
            "strona nie znaleziona",
            "nie znaleziono",
            "użytkownik nie istnieje",
        )
    )


def _text_says_not_found(text):
    t = _normalize(text or "")
    if _title_says_not_found(t):
        return True
    return any(
        marker in t
        for marker in (
            "no results found",
            "no results for",
            "no gifs found",
            "no posts found",
            "no users found",
            "no user found",
            "no profile found",
            "no accounts found",
            "nothing found",
            "couldn't find",
            "could not find",
            "cannot find",
            "no such account",
            "there's nothing here",
            "no data found",
            "resource not found",
            "resource could not be found",
        )
    )


def _title_says_auth(title):
    text = _normalize(title or "")
    return any(
        marker in text
        for marker in ("log in", "login", "sign in", "sign up", "register", "create account", "authentication")
    )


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
    location = unquote(parsed.netloc + parsed.path)
    return _has_nick(location, user)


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


def extract_fields(driver, site_config):
    results = {}

    for field_name, config in site_config.items():
        try:
            if config["by"] == "css":
                element = WebDriverWait(driver, 5).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, config["selector"]))
                )
            elif config["by"] == "xpath":
                element = WebDriverWait(driver, 5).until(
                    EC.presence_of_element_located((By.XPATH, config["selector"]))
                )
            else:
                continue
            attr = config.get("attr")
            results[field_name] = element.get_attribute(attr) if attr else element.text.strip()
        except TimeoutException:
            results[field_name] = None
        except Exception as e:
            emit_progress(f"[DEBUG] Failed to extract {field_name}: {e}")
            results[field_name] = None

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
    return any(
        marker in text
        for marker in (
            "err_internet_disconnected",
            "disconnected",
            "chrome not reachable",
            "invalid session",
            "session deleted",
            "timed out receiving message from renderer",
            "target window already closed",
            "not connected to devtools",
            "failed to start chrome",
        )
    )


def _driver_error_text(message, limit=120):
    text = " ".join(str(message or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _restart_driver():
    close_driver()
    get_driver()


def _load(url, delay):
    """Load url, poll for rendered text, return (page, error_kind)."""
    # Each worker thread owns its Chrome (get_driver is thread-local).
    drv = get_driver()
    for attempt in (0, 1):
        timed_out = False
        try:
            drv.set_page_load_timeout(LOAD_TIMEOUT_SECONDS)
            drv.get(url)
        except (TimeoutException, ReadTimeoutError):
            # The page is often already rendered and only trackers keep the
            # load event pending. Stop loading and classify the snapshot
            # instead of discarding the whole site.
            timed_out = True
            try:
                drv.execute_script("window.stop();")
            except Exception:
                pass
        except (WebDriverException, Urllib3HTTPError) as e:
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
                emit_progress(f"[DRIVER] restarting Chrome after: {short}")
                _restart_driver()
                drv = get_driver()
                continue
            emit_progress(f"[DRIVER ERROR] {short} :: {url}")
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
            time.sleep(0.7)
            page = _page_snapshot()
            text_now = _normalize(main_text(page))
            if len(text_now) >= 40 and text_now == last_text:
                if stable_since is not None and time.time() - stable_since >= 0.7:
                    break
            else:
                stable_since = time.time() if len(text_now) >= 40 else None
            last_text = text_now

        if timed_out:
            page["timed_out"] = True
            usable = (
                len(_normalize(main_text(page))) >= 40
                and _same_page_url(url, page.get("final", ""))
            )
            if not usable:
                if attempt == 0:
                    emit_progress(f"[TIMEOUT] retrying with fresh Chrome: {url}")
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
    key = _control_cache_key(site_url)
    with _control_cache_lock:
        if key in _control_cache:
            return _control_cache[key]
    page, _err = _load(site_url + CONTROL_USER, 2)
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
    on screen. In a redirected log it prints one compact line per site so
    the log records where a run stopped.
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
        self._base = ""
        self._frame = 0
        self._drawn = False
        self._stopped = False
        self._workers = 0
        if self._tty:
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def _format_base(self, idx, url):
        counter = f"[{idx}/{self.total}]"
        columns = max(20, shutil.get_terminal_size((80, 20)).columns)
        # Reserve one char for the spinner, one space and one margin.
        avail = max(8, columns - len(counter) - 3)
        return f"{counter} {_clip_progress_text(url, avail)}"

    def set_workers(self, n):
        if not self._tty:
            return
        with self._lock:
            self._workers = max(0, int(n))

    def _workers_suffix(self):
        workers = getattr(self, "_workers", 0)
        return f" workers={workers}" if workers > 1 else ""

    def _draw_locked(self):
        frame = self.FRAMES[self._frame % len(self.FRAMES)]
        self._stream.write(f"\r\x1b[K{frame} {self._base}{self._workers_suffix()}")
        self._stream.flush()
        self._drawn = True

    def _run(self):
        while not self._stop_event.wait(self._interval):
            with self._lock:
                if self._stopped or not self._base:
                    continue
                self._frame += 1
                try:
                    self._draw_locked()
                except Exception:
                    return

    def _clear_locked(self):
        if self._tty and self._drawn:
            self._stream.write("\r\x1b[K")
            self._stream.flush()
            self._drawn = False

    def set(self, idx, url):
        clean = _clean_progress_text(url)
        with self._lock:
            if self._stopped:
                return
            if self._tty:
                self._base = self._format_base(idx, clean)
                try:
                    self._draw_locked()
                except Exception:
                    pass
            else:
                self._stream.write(f"[{idx}/{self.total}] {clean}\n")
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


def progress_set(idx, url):
    if _progress is not None:
        _progress.set(idx, url)


def progress_stop():
    global _progress
    if _progress is not None:
        current = _progress
        _progress = None
        current.stop()


def progress_set_workers(n):
    if _progress is not None:
        _progress.set_workers(n)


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
    """
    if user is None:
        # Verbose callers that pass only a URL: recover the nick from the
        # trailing path segment so classification never silently degrades.
        user = url.rstrip("/").rsplit("/", 1)[-1].rsplit("@", 1)[-1]

    page, err_kind = _load(url, delay)
    color = Fore.GREEN if _color_enabled() else ""
    reset = Style.RESET_ALL if color else ""
    if page is None:
        yel = Fore.YELLOW if _color_enabled() else ""
        red = Fore.RED if _color_enabled() else ""
        grey = Fore.LIGHTBLACK_EX if _color_enabled() else ""
        if err_kind == "dns":
            emit_progress(f"{grey}[DNS]{reset} Could not resolve: {url}")
        elif err_kind == "connection":
            emit_progress(f"{yel}[REFUSED]{reset} {url}")
        elif err_kind == "timeout":
            emit_progress(f"{yel}[TIMEOUT]{reset} {url}")
        elif err_kind == "driver":
            emit_progress(f"{red}[DRIVER]{reset} {url}")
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
            verdict = classify_page(page, control_page, message, user)

    if verdict == "found":
        tag = f"{Fore.GREEN}+{reset}" if color else "+"
        emit_progress(f"[{tag}] {url}")
        result = {"url": url, "found": True, "status": 200, "verdict": "found"}
        if field_config:
            extracted = extract_fields(get_driver(), field_config)
            found_fields = {k: v for k, v in extracted.items() if v is not None}
            if found_fields:
                cyan = Fore.CYAN if color else ""
                yellow = Fore.YELLOW if color else ""
                emit_progress(f"    {cyan}Scraped Data:{reset}")
                for key, value in found_fields.items():
                    emit_progress(f"      {yellow}{key}:{reset} {value}")
            result["data"] = extracted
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

    if allsites:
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
    with _host_lock(_site_host_key(canonical)):
        res = check_site(
            url, error_message, field_config, False, delay,
            user=user, site_url=canonical,
        )
    if res is None:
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
    driver = None
    with _drivers_lock:
        if drv in _drivers:
            _drivers.remove(drv)
    _quit_driver_object(drv, timeout=5)


def close_all_drivers(timeout=5):
    global driver
    with _drivers_lock:
        drivers = list(_drivers)
        _drivers.clear()
    _thread_local.driver = None
    driver = None
    ok = True
    for drv in drivers:
        ok = _quit_driver_object(drv, timeout=timeout) and ok
    return ok


def close_driver_with_timeout(timeout=5):
    return _quit_driver_object(getattr(_thread_local, "driver", driver), timeout=timeout)

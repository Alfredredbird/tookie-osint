import os
import re
import csv
import sys
import json
import time
import random
import signal
import socket
import platform
import requests
import threading
from modules.scraped import scraped_fields
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from colorama import Fore, Style
from urllib.parse import unquote, urlparse
from modules.webscraper import *  # noqa: F401,F403
from modules.webscraper import _site_host_key, shutdown_event  # noqa: F401

# Proxy used by every request in this module, set once from the CLI flags.
TOR_PROXY = "socks5h://127.0.0.1:9050"
TOR_PROXY_CHROME = "socks5://127.0.0.1:9050"

_PROXIES = None

def proxy_endpoint(proxy=None, tor=False, for_chrome=False):
    # socks5h resolves DNS on the Tor side so hostnames never reach the local
    # resolver. Chrome does that itself for socks5:// and rejects socks5h.
    if tor:
        return TOR_PROXY_CHROME if for_chrome else TOR_PROXY
    return proxy or None

def set_proxies(proxy=None, tor=False):
    global _PROXIES
    endpoint = proxy_endpoint(proxy, tor)
    _PROXIES = {"http": endpoint, "https": endpoint} if endpoint else None
    return _PROXIES

def tor_is_running(host="127.0.0.1", port=9050, timeout=3):
    # Without this, --tor with no daemon running fails once per site.
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False

# Fix for the CVE
# Restrict caller-supplied usernames to a safe filename fragment before they
# are used as output file paths. Without this, "-u ../../../tmp/x" (or any
# -U userfile line containing path separators) would let the caller steer the
# output file anywhere the invoking user can write. Replaces every character
# outside [A-Za-z0-9._-] with "_", collapses ".." sequences, refuses empty
# or dot-only results, and caps length at 128.
_UNSAFE_FILENAME_CHARS = re.compile(r"[^A-Za-z0-9._-]")


def _safe_filename(user):
    if not isinstance(user, str):
        user = str(user)
    safe = _UNSAFE_FILENAME_CHARS.sub("_", user)
    safe = safe.replace("..", "_")
    safe = safe.strip(".")
    if not safe:
        safe = "output"
    return safe[:128]


# shutdown event lives in modules.webscraper so workers and the stability
# wait read the same flag the signal handler sets. First Ctrl+C asks the scan
# to stop and still saves partial results; a second Ctrl+C exits immediately
# so a stuck Selenium request cannot keep the terminal hostage.
def handle_sigint(sig, frame):
    if shutdown_event.is_set():
        try:
            os.write(2, b"\n[!] Force exit\n")
        except OSError:
            pass
        os._exit(130)
    shutdown_event.set()

signal.signal(signal.SIGINT, handle_sigint)


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
#loads sites from the json

def load_sites(debug=False, start_site=None):
    if debug:
        print("Opening site list file")

    sites_file = os.path.join(BASE_DIR, "sites", "sites.json")

    with open(sites_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    # If no starting site was provided, load everything. The whole entry is
    # kept, not just the url, because scan_site needs its errorMessage.
    if start_site is None:
        urls = list(data)

    else:
        # Find the first entry containing the provided text
        start_index = None

        for i, entry in enumerate(data):
            if start_site.lower() in entry["site"].lower():
                start_index = i
                break

        if start_index is None:
            # A stale .tookie names a site that is no longer in the list.
            # Raising here used to abort the scan before the first request.
            print(
                f"[!] Could not find restore site {start_site}. "
                "Starting from the beginning."
            )
            urls = list(data)
        else:
            # Start at the matching entry and include everything after it
            urls = data[start_index:]

    if debug:
        print(f"Loaded {len(urls)} URLs")

    return urls


def load_sites_for_scan(user_count, skip_restore, debug=False, restore_loader=None):
    if user_count == 1 and not skip_restore:
        if restore_loader is None:
            from modules.files import load_restore

            restore_loader = load_restore
        return load_sites(debug, restore_loader())
    return load_sites(debug)


# loads the json fields for scraping
def load_fields():
    fields_file = os.path.join(BASE_DIR, "sites", "fields.json")
    with open(fields_file, "r") as f:
        return json.load(f)

# grabs version info and such
def get_info():
 version_file = os.path.join(BASE_DIR, "config", "version")
 with open(version_file, "r") as f:
    lines = f.readline()
    f.close()
    return lines

# scan file
def scan_file(user, num, data=""):
    safe_user = _safe_filename(user)
    if num == 0:
        # write header
        with open(f"{safe_user}.txt", "a") as scanfile:
            scanfile.write(f"Tookie-OSINT {get_info()}\n\n")
            scanfile.close()
    elif num == 1:
        #write url
        with open(f"{safe_user}.txt", "a") as scanfile:
            scanfile.write(f"{data}\n")
            scanfile.close()

# Assembles success/fail string
def sitestring(url, user, code, found=None, colored=True):
    if url == "":
        return "No URL"
    if user == "":
        return "No Username"
    if code == "":
        return "No Code or Bugged code"

    # The caller decides this, because it also reads the page body. Falling
    # back to the status code keeps older callers working.
    if found is None:
        found = 200 <= code <= 305

    if found:
        symbol = "+"
        if colored:
            symbol = Fore.GREEN + "+" + Fore.RESET
        return f"[{symbol}] {url}{user}"
    elif code < 500:
        symbol = "-"
        if colored:
            symbol = Fore.RED + "-" + Fore.RESET
        return f"[{symbol}] {url}{user}"
    elif 500 <= code <= 600:
        symbol = "E"
        if colored:
            symbol = Fore.YELLOW + "E" + Fore.RESET
        return f"[{symbol}] {url}{user}"

def get_system_data(threads, skip_headers):
    """Print basic system information."""
    arc = platform.machine()
    system = platform.system()
    python_version = platform.python_version()
    node = platform.node()

    system_lower = system.lower()

    if "linux" in system_lower:
        os_color = Fore.YELLOW
    elif "nt" in system_lower or "windows" in system_lower:
        os_color = Fore.BLUE
    else:
        os_color = Fore.RESET

    print(f"    CPU: {arc}")
    print(f"    OS: {os_color}{system}{Fore.RESET}")
    print(f"    System: {Fore.RED}{node}{Fore.RESET}")
    print(f"    Python Version: {Fore.BLUE}{python_version}{Fore.RESET}")
    print(f"    Threads: {Fore.GREEN}{threads}{Fore.RESET}")

    headers_loaded = 0 if skip_headers else count_header_lines()
    print(f"    Headers Loaded: {headers_loaded}")

    print("    " + "=" * 45)

# grabs header file from github
def get_header_file(debug=False):
    url = "https://raw.githubusercontent.com/Alfredredbird/user-agentl-ist/refs/heads/main/header.txt"
    # Use BASE_DIR here
    save_path = os.path.join(BASE_DIR, "sites", "headers.txt")

    if os.path.isfile(save_path):
        if debug:
            print("[+] headers.txt already exists, skipping download")
        return

    choice = input(
        "[?] headers.txt not found.\n"
        "    Download it from GitHub? (y/n): "
    ).strip().lower()

    if choice not in ("y", "yes"):
        print("[-] Skipped downloading headers.txt")
        return

    os.makedirs(os.path.dirname(save_path), exist_ok=True)
    try:
        print("[*] Downloading headers.txt...")
        response = requests.get(url, timeout=10, proxies=_PROXIES)
        response.raise_for_status()

        with open(save_path, "w", encoding="utf-8") as f:
            f.write(response.text)

        print(f"[+] headers.txt downloaded successfully at {save_path}")

    except requests.RequestException as e:
        print(f"[!] Failed to download headers.txt: {e}")

# makes needed directories
def make_sys_dirs(debug=False):
    dirs = ["sites","lang","docs","config","modules"]
    for dir in dirs:
        try:
         os.mkdir(dir)
        except Exception:
            if debug:
             print(dir + " folder is here")
            continue

def count_header_lines(path=None):
    if path is None:
        path = os.path.join(BASE_DIR, "sites", "headers.txt")
    count = 0
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip(): 
                count += 1
    return count

def load_user_agents(path=None):
    if path is None:
        path = os.path.join(BASE_DIR, "sites", "headers.txt")
    if not os.path.isfile(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]


# scan sites
def usable_error_message(error_message):
    # "none" is a placeholder in sites.json, not text any page actually shows.
    # Matching it literally is worse than useless, because "none" appears in
    # the css of nearly every page, so those sites could never report a hit.
    error_message = (error_message or "").strip()
    if error_message.lower() in ("", "none", "no error message defined"):
        return ""
    return error_message


# A username no one can have. Built once per run and reused for every site, so
# a site only ever has to show us its "no such user" page a single time.
_CONTROL_USER = "zq" + "".join(
    random.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(10)
)
_CONTROL_CACHE = {}
_CONTROL_LOCK = threading.Lock()


def control_response(site, headers):
    # Cached per site because a -U run scans many usernames against the same
    # list, and the control page does not change between them.
    with _CONTROL_LOCK:
        if site in _CONTROL_CACHE:
            return _CONTROL_CACHE[site]
    try:
        control = requests.get(
            site + _CONTROL_USER, headers=headers, timeout=10, proxies=_PROXIES
        )
    except requests.RequestException:
        control = None
    with _CONTROL_LOCK:
        _CONTROL_CACHE[site] = control
    return control


def _mask_echoed_username(text, username, width):
    if not text or not username:
        return text or ""
    pattern = re.compile(
        r"(?<![A-Za-z0-9._-])" + re.escape(username) + r"(?![A-Za-z0-9._-])",
        re.IGNORECASE,
    )
    return pattern.sub("*" * width, text)


def same_response(r, control, user):
    if control is None or control.status_code != r.status_code:
        return False
    width = max(len(user or ""), len(_CONTROL_USER))
    a = len(_mask_echoed_username(r.text, user, width))
    b = len(_mask_echoed_username(control.text, _CONTROL_USER, width))
    if not a or not b:
        return a == b
    return abs(a - b) / max(a, b) < 0.02


def is_found(code, body, error_message="", final_url="", user=""):
    if not 200 <= code < 400:
        return False

    if final_url and user:
        # Host and path, never the query. Login walls keep the username in a
        # ?next= parameter, while sites like gumroad move it into a subdomain.
        parsed = urlparse(final_url)
        # Host and path are percent-decoded. A profile for "alice smith"
        # keeps that name as alice%20smith, which the raw comparison missed.
        location = unquote(parsed.netloc + parsed.path).lower()
        if user.lower() not in location:
            return False

    error_message = usable_error_message(error_message)
    if not error_message:
        return True
    return error_message.lower() not in body.lower()


def scan_site(entry, user, debug, skip_headers, user_agents, allsites=False, args=None):
    if shutdown_event.is_set():
        return None

    site = entry["site"]
    error_message = entry.get("errorMessage") or ""
    url = site + user
    result = {
        "url": url,
        "found": False,
        "status": None
    }

    try:
        headers = None
        if not skip_headers and user_agents:
            headers = {"User-Agent": random.choice(user_agents)}

        r = requests.get(url, headers=headers, timeout=10, proxies=_PROXIES)
        if shutdown_event.is_set():
            return None

        code = r.status_code
        found = is_found(code, r.text, error_message, r.url, user)

        # Only candidate hits are worth a second request, so the cost is one
        # extra fetch per hit rather than one per site.
        if found and user.lower() != _CONTROL_USER:
            found = not same_response(r, control_response(site, headers), user)

        result["status"] = code
        result["found"] = found

        if debug:
            print(f"[DEBUG] Hit: {url} Code: {code}")

        # 🔹 PRINT LOGIC
        if found or allsites:
            print(sitestring(site, user, code, found))

        # 🔹 RETURN LOGIC
        if found or allsites:
            return result

        return None

    except requests.RequestException as e:
        if debug:
            print(f"[!] Skipping {url}: {e}")

        if allsites:
            return result

        return None


# file writing related functions
def write_txt(user, results):
    path = result_path_for(user, "txt")
    with open(path, "w") as f:
        f.write(f"Tookie-OSINT {get_info()}\n\n")
        f.write("found url\n")
        for r in results:
            f.write(f"{str(r['found']).lower():<6} {r['url']}\n")
            for name, value in scraped_fields(r).items():
                f.write(f"         {name}: {value}\n")
    return path

def write_csv(user, results):
    path = result_path_for(user, "csv")
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["found", "url", "status", "data"])
        for r in results:
            data = "; ".join(f"{k}: {v}" for k, v in scraped_fields(r).items())
            writer.writerow([r["found"], r["url"], r["status"], data])
    return path

def write_json(user, results):
    path = result_path_for(user, "json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    return path


def format_webscraper_report(results, total=None, color=False, results_path=None):
    """Final report block: found URLs, unknown reasons, not-found count."""
    found = [r for r in results if r.get("verdict") == "found"]
    unknown = [r for r in results if r.get("verdict") == "unknown"]
    not_found = [r for r in results if r.get("verdict") == "not_found"]

    green = Fore.GREEN if color else ""
    bold = Style.BRIGHT if color else ""
    yellow = Fore.YELLOW if color else ""
    reset = Style.RESET_ALL if color else ""
    lines = []
    if found:
        lines.append(f"{bold}{green}Found ({len(found)}):{reset}")
        for item in found:
            lines.append(f"  {green}{item.get('url', '')}{reset}")
    else:
        lines.append("Found: none")

    if unknown:
        reasons = {}
        for item in unknown:
            reason = item.get("reason") or "unknown"
            reasons[reason] = reasons.get(reason, 0) + 1
        breakdown = ", ".join(
            f"{reason} {count}"
            for reason, count in sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0]))
        )
        lines.append(f"{yellow}Unknown: {len(unknown)} ({breakdown}){reset}")
    else:
        lines.append("Unknown: 0")

    lines.append(f"Not found: {len(not_found)}")
    if total is not None and len(results) != total:
        lines.append(f"Checked: {len(results)}/{total} sites")
    if results_path:
        lines.append(f"Results: {results_path}")
    return "\n".join(lines)


def _normalize_result(res, url):
    if res is None:
        return {
            "url": url, "found": False, "status": None,
            "verdict": "not_found", "reason": "not_found",
        }
    if res.get("verdict") == "found":
        res.setdefault("reason", "found")
    return res


def _ordered_host_tasks(entries, user, field_configs, delay):
    """Build (idx, task) items ordered so no two workers take one host.

    Hosts are taken round-robin: pick the next site whose host is free,
    preferring sites in list order. Each task is
    (idx, entry, user, delay, field_config) for webscraper._check_one.
    """
    pending = []
    for idx, entry in enumerate(entries, start=1):
        site_url = entry.get("site", "")
        canonical = canonical_site(site_url)
        host = canonical.replace("https://", "").replace("http://", "").split("/")[0]
        domain = host.removeprefix("www.")
        site_fields = None
        if field_configs:
            site_fields = field_configs.get(domain) or field_configs.get(host)
        effective_delay = delay if delay else 2
        pending.append(
            (_site_host_key(canonical), idx, (idx, entry, user, effective_delay, site_fields))
        )

    lanes = defaultdict(list)
    for host_key, idx, task in pending:
        lanes[host_key].append((idx, task))

    ordered = []
    while lanes:
        for host_key in list(lanes.keys()):
            idx, task = lanes[host_key].pop(0)
            ordered.append(task)
            if not lanes[host_key]:
                del lanes[host_key]
    return ordered


def result_path_for(user, output_format):
    """Path write_to_file will use for this user and format."""
    return f"{_safe_filename(user)}.{output_format}"


def scan_webscraper(user, field_configs=None, debug=False, skip_headers=False, user_agents=None, delay=None, allsites=False, workers=1, results_path=None):
    """
    Render sites.json templates through the webscraper and classify each one
    as found / not_found / unknown. Returns every classified result (one per
    site) so -o files are complete; upstream discarded -W results (bug #113).
    """
    if user_agents is None:
        user_agents = []

    if debug:
        print("[*] Loading sites with error messages...")
    sites_file = os.path.join(BASE_DIR, "sites", "sites.json")
    with open(sites_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    from modules.webscraper import (
        _check_one,
        _color_enabled,
        _driver_error_text,
        _host_of,
        _site_host_key,
        canonical_site,
        check_site,
        close_all_drivers,
        close_driver,
        dedupe_sites,
        emit_progress,
        progress_active,
        progress_done,
        progress_start,
        progress_stop,
    )

    entries = dedupe_sites(data)
    results_by_idx = {}
    workers_n = max(1, int(workers or 1))
    effective_delay = delay if delay else 2
    color = _color_enabled()

    def _record(idx, res, url):
        results_by_idx[idx] = _normalize_result(res, url)

    print(f"Scanning {len(entries)} sites for {user} (workers: {workers_n})")
    try:
        progress_start(len(entries))
        if workers_n == 1:
            for idx, entry in enumerate(entries, start=1):
                if shutdown_event.is_set():
                    break
                site_url = entry.get("site", "")
                canonical = canonical_site(site_url)
                error_message = entry.get("errorMessage", "No error message defined")
                domain = canonical.replace("https://", "").replace("http://", "").split("/")[0].removeprefix("www.")
                url = canonical + user
                site_fields = None
                if field_configs:
                    host = canonical.replace("https://", "").replace("http://", "").split("/")[0]
                    site_fields = field_configs.get(domain) or field_configs.get(host)
                progress_active(idx, url)
                if delay:
                    res = check_site(url, error_message, site_fields, allsites, delay, user=user, site_url=canonical)
                else:
                    res = check_site(url, error_message, site_fields, allsites, user=user, site_url=canonical)
                if shutdown_event.is_set():
                    break
                normalized = _normalize_result(res, url)
                results_by_idx[idx] = normalized
                progress_done(idx, url, found=(normalized.get("verdict") == "found"))
                if debug:
                    emit_progress(f"Expected error message: {error_message}")
        else:
            tasks = _ordered_host_tasks(entries, user, field_configs, effective_delay)
            task_url = {t[0]: canonical_site(t[1].get("site", "")) + user for t in tasks}
            task_error = {t[0]: t[1].get("errorMessage", "No error message defined") for t in tasks}
            executor = ThreadPoolExecutor(max_workers=workers_n, thread_name_prefix="webscraper-worker")
            futures = {}
            try:
                for task in tasks:
                    if shutdown_event.is_set():
                        break
                    futures[executor.submit(_check_one, task)] = task[0]
                pending = dict(futures)
                while pending and not shutdown_event.is_set():
                    done, _ = wait(list(pending), timeout=0.2, return_when=FIRST_COMPLETED)
                    for future in done:
                        idx = pending.pop(future)
                        if future.cancelled():
                            continue
                        try:
                            _idx, res = future.result()
                        except Exception as exc:  # worker crashed: keep going
                            emit_progress(
                                f"[DRIVER] {_host_of(task_url[idx])} - worker failed: {_driver_error_text(exc)}"
                            )
                            res = {"url": task_url[idx], "found": False, "status": None, "verdict": "unknown", "reason": "driver"}
                        if shutdown_event.is_set():
                            break
                        _record(idx, res, task_url[idx])
                        verdict = results_by_idx[idx].get("verdict")
                        progress_done(idx, task_url[idx], found=(verdict == "found"))
                        if debug:
                            emit_progress(f"Expected error message: {task_error[idx]}")
                    if shutdown_event.is_set():
                        break
            finally:
                if shutdown_event.is_set():
                    for future in futures:
                        future.cancel()
                    # Quit Chrome first: it unblocks workers still inside
                    # driver.get(), then do not wait on queued tasks.
                    close_all_drivers(timeout=2)
                    executor.shutdown(wait=False, cancel_futures=True)
                else:
                    executor.shutdown(wait=True, cancel_futures=True)
                    close_all_drivers()
    finally:
        # Sequential path reuses the main-thread driver; quit it with a
        # timeout so a hung quit cannot strand Chrome after the scan.
        if workers_n == 1:
            close_driver()
        progress_stop()

    interrupted = shutdown_event.is_set()
    results = [results_by_idx[i] for i in sorted(results_by_idx)]
    print()
    print("=" * 54)
    if color:
        title_color = Fore.YELLOW if interrupted else Fore.GREEN
        reset_color = Style.RESET_ALL
    else:
        title_color = reset_color = ""
    status = "Scan interrupted" if interrupted else "Scan complete"
    print(f"{title_color}  {status}: {user} - {len(results)}/{len(entries)} sites, workers: {workers_n}{reset_color}")
    print("=" * 54)
    print(
        format_webscraper_report(
            results, total=len(entries), color=color, results_path=results_path
        )
    )
    print("=" * 54)
    if interrupted:
        print("[!] Stopped by Ctrl+C - partial results saved.")
    return results

def write_to_file(user, results, output_format):
    if output_format == "txt":
        return write_txt(user, results)
    elif output_format == "csv":
        return write_csv(user, results)
    elif output_format == "json":
        return write_json(user, results)
    return None

def check_update():
    
    # Checks if a new version of Tookie-OSINT is available.
    
    remote_url = "https://raw.githubusercontent.com/Alfredredbird/tookie-osint/refs/heads/main/config/version"
    local_version = get_info().strip()

    try:
        response = requests.get(remote_url, timeout=10, proxies=_PROXIES)
        response.raise_for_status()
        latest_version = response.text.strip()

        if latest_version == local_version:
            print(f"[✓] You are running the latest version: {local_version}")
            return False, latest_version
        else:
            print(f"[!] Update available! Local: {local_version} → Latest: {latest_version}")
            time.sleep(1)
            return True, latest_version

    except requests.RequestException as e:
        print(f"[!] Failed to check for updates: {e}")
        return False, local_version

def is_arch():
    # --- Arch Linux Package Check ---
 if os.path.exists("/etc/arch-release"):
    try:
        import selenium
        import webdriver_manager
    except ImportError:
        print(f"\n{Fore.YELLOW}[!] Arch Linux detected. You need to install the webdriver manger and selenium before using the webscraper.")
        print(f"{Fore.YELLOW}    if you already have it installed, ignore this meesage.")
        print(f"{Fore.CYAN}    Run: sudo pacman -S python-selenium python-webdriver-manager")
        print(f"{Fore.CYAN}    Or if using an AUR helper: yay -S python-selenium python-webdriver-manager\n")

def load_user_file(path):
    with open(path, "r", encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]

def motd():
    try:
        request = requests.get(
            "https://raw.githubusercontent.com/Alfredredbird/tookie-osint/main/config/motd",
            timeout=5,
            proxies=_PROXIES
        )

        if request.status_code == 200:
            print(request.text)
            print("    ==============================================" + Fore.RESET)
        else:
            with open(os.path.join(BASE_DIR, "config", "motd"), "r", encoding="utf-8") as f:
                print(f.read())
            print("    ==============================================" + Fore.RESET)

    except requests.RequestException:
        print("Failed to fetch the message of the day.")
        print("    ==============================================" + Fore.RESET)

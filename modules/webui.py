import locale
import os
import threading
import webbrowser

from flask import Flask, render_template
from werkzeug.serving import make_server


def _language_from_locale(locale_name):
    language = (
        locale_name.split(".", 1)[0]
        .split("@", 1)[0]
        .replace("-", "_")
        .split("_", 1)[0]
        .lower()
    )
    return "de" if language in ("de", "german", "deutsch") else "en"


def detect_ui_language():
    for locale_name in (
        os.environ.get("LC_ALL"),
        os.environ.get("LC_MESSAGES"),
        os.environ.get("LANG"),
    ):
        if not locale_name:
            continue
        return _language_from_locale(locale_name)

    system_locale = locale.getlocale()[0] or ""
    return _language_from_locale(system_locale)


app = Flask(
    __name__,
    template_folder="WebUI",
    static_folder="WebUI/static",
    static_url_path="/static",
)


@app.get("/")
def home():
    return render_template(
        "tookie-osint.html",
        initial_results=app.config.get("initial_results", []),
        ui_language=detect_ui_language(),
    )


def run_webui(results=None):
    app.config["initial_results"] = results or []
    server = make_server("127.0.0.1", 5000, app)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"Tookie-OSINT WebUI: {url}")
    print("Scan results are served locally only. Press Ctrl+C to stop the WebUI.")

    try:
        if not webbrowser.open(url):
            print(f"Open this URL in your browser: {url}")
        server_thread.join()
    except KeyboardInterrupt:
        print("\nStopping WebUI...")
    finally:
        server.shutdown()
        server_thread.join()

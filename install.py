#!/usr/bin/env python3
"""Invoice Desk installer. Works on Windows, macOS and Linux with Python 3.10+.

    python install.py              # everything: dependencies, then the setup page
    python install.py --deps-only  # only create .venv and install dependencies
    python install.py --configure  # only open the setup page (API key, login)
    python install.py --no-browser # print the setup page link instead of opening it

The setup page runs on 127.0.0.1 only. The API key and password you type there are
written straight to .env (the password only as a hash). Nothing is printed to the
terminal, so an AI assistant running this script never sees them.

Uses only the standard library until the virtual environment exists.
"""
import argparse
import html
import json
import os
import secrets
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(ROOT, ".venv")
ENV_PATH = os.path.join(ROOT, ".env")
MIN_PY = (3, 10)


def venv_python():
    if os.name == "nt":
        return os.path.join(VENV, "Scripts", "python.exe")
    return os.path.join(VENV, "bin", "python")


def say(msg):
    print(f"[invoice-desk] {msg}", flush=True)


# ---------------------------------------------------------------- dependencies

def install_deps():
    if sys.version_info < MIN_PY:
        sys.exit(f"Python {MIN_PY[0]}.{MIN_PY[1]}+ is required, this is {sys.version.split()[0]}.")
    py = venv_python()
    if not os.path.exists(py):
        say("Creating virtual environment in .venv ...")
        subprocess.check_call([sys.executable, "-m", "venv", VENV])
    say("Installing dependencies (this can take a minute) ...")
    subprocess.check_call([py, "-m", "pip", "install", "--quiet", "--upgrade", "pip"])
    subprocess.check_call([py, "-m", "pip", "install", "--quiet", "-r", os.path.join(ROOT, "requirements.txt")])
    say("Dependencies installed.")


# ---------------------------------------------------------------- .env helpers

def read_env():
    values = {}
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    values[k.strip()] = v.strip()
    return values


def write_env(updates):
    values = read_env()
    values.update(updates)
    lines = [f"{k}={v}" for k, v in values.items()]
    tmp = ENV_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Written by install.py. Do not commit, do not paste into chats.\n")
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, ENV_PATH)
    if os.name != "nt":
        os.chmod(ENV_PATH, 0o600)


def check_anthropic_key(key):
    """Return None if the key works, else a short reason. Never logs the key."""
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/models?limit=1",
        headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15):
            return None
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return "Anthropic rejected this key. Check that you copied all of it."
        return f"Anthropic answered with HTTP {e.code}. Try again in a minute."
    except Exception:
        return "Could not reach api.anthropic.com. Check your internet connection."


# ---------------------------------------------------------------- setup page

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Invoice Desk setup</title>
<style>
 body{{font:16px/1.5 system-ui,sans-serif;max-width:520px;margin:48px auto;padding:0 20px;color:#111}}
 h1{{font-size:24px;margin:0 0 4px}} p.sub{{color:#555;margin:0 0 28px}}
 label{{display:block;font-weight:600;margin:18px 0 6px}}
 input{{width:100%;box-sizing:border-box;padding:10px;font:inherit;border:1px solid #bbb;border-radius:6px}}
 small{{color:#666;display:block;margin-top:4px}}
 button{{margin-top:26px;padding:12px 20px;font:inherit;font-weight:600;border:0;border-radius:6px;background:#111;color:#fff;cursor:pointer}}
 .err{{background:#fde8e8;border:1px solid #e99;padding:10px;border-radius:6px}}
 .ok{{background:#e6f6ea;border:1px solid #8c8;padding:14px;border-radius:6px}}
</style>
<h1>Invoice Desk setup</h1>
<p class="sub">Everything you type here is saved only to the <code>.env</code> file on this computer.
The assistant helping you install does not see it.</p>
{body}
</html>"""

FORM = """{error}
<form method="post" action="/save?t={token}" autocomplete="off">
 <label for="key">Anthropic API key</label>
 <input id="key" name="key" type="password" placeholder="sk-ant-..." {key_required}>
 <small>{key_hint}</small>
 <label for="user">Login name for the app</label>
 <input id="user" name="user" value="{user}" required>
 <label for="pw">Password for the app</label>
 <input id="pw" name="pw" type="password" {pw_required} minlength="8">
 <small>{pw_hint}</small>
 <button>Save</button>
</form>"""

DONE = """<div class="ok"><b>Saved.</b> You can close this tab and go back to your assistant.<br>
Start the app any time with <code>python start.py</code>.</div>"""


def run_setup_page(open_browser=True):
    # Must run inside the venv: werkzeug produces the password hash the app checks.
    from werkzeug.security import generate_password_hash

    token = secrets.token_urlsafe(16)
    done = threading.Event()
    existing = read_env()
    have_key = bool(existing.get("ANTHROPIC_API_KEY"))
    have_pw = bool(existing.get("APP_PASSWORD_HASH"))

    def form(error=""):
        return PAGE.format(body=FORM.format(
            token=token,
            error=f'<p class="err">{html.escape(error)}</p>' if error else "",
            user=html.escape(existing.get("APP_USERNAME", "admin")),
            key_required="" if have_key else "required",
            key_hint=("A key is already saved. Leave empty to keep it."
                      if have_key else
                      'Create one at <a href="https://console.anthropic.com/settings/keys" target="_blank">console.anthropic.com</a> (needs a few dollars of credit).'),
            pw_required="" if have_pw else "required",
            pw_hint=("A password is already set. Leave empty to keep it."
                     if have_pw else "At least 8 characters. Stored only as a hash."),
        ))

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep secrets and noise out of the terminal
            pass

        def _send(self, body, code=200):
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _token_ok(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            return secrets.compare_digest(q.get("t", [""])[0], token)

        def do_GET(self):
            if not self._token_ok():
                return self._send("Open the link printed by install.py.", 403)
            self._send(form())

        def do_POST(self):
            if not self._token_ok():
                return self._send("Forbidden", 403)
            length = int(self.headers.get("Content-Length", 0))
            fields = urllib.parse.parse_qs(self.rfile.read(length).decode("utf-8"))
            key = fields.get("key", [""])[0].strip()
            user = fields.get("user", ["admin"])[0].strip() or "admin"
            pw = fields.get("pw", [""])[0]

            updates = {"APP_USERNAME": user}
            if key:
                problem = check_anthropic_key(key)
                if problem:
                    return self._send(form(problem))
                updates["ANTHROPIC_API_KEY"] = key
            elif not have_key:
                return self._send(form("Paste your Anthropic API key."))
            if pw:
                if len(pw) < 8:
                    return self._send(form("The password needs at least 8 characters."))
                updates["APP_PASSWORD_HASH"] = generate_password_hash(pw)
            elif not have_pw:
                return self._send(form("Choose a password for the app."))
            if not existing.get("SECRET_KEY"):
                updates["SECRET_KEY"] = secrets.token_hex(32)
            write_env(updates)
            self._send(PAGE.format(body=DONE))
            done.set()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    url = f"http://127.0.0.1:{server.server_address[1]}/?t={token}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    say("Setup page is ready. Fill it in, in your browser:")
    say(url)
    if open_browser:
        webbrowser.open(url)
    say("Waiting for the form to be saved (Ctrl+C to cancel) ...")
    try:
        done.wait()
    except KeyboardInterrupt:
        say("Cancelled. Nothing was saved.")
        sys.exit(1)
    server.shutdown()
    env = read_env()
    status = {k: ("set" if env.get(k) else "missing")
              for k in ("ANTHROPIC_API_KEY", "APP_PASSWORD_HASH", "SECRET_KEY")}
    say("Saved .env: " + json.dumps(status))
    say("Done. Start the app with: python start.py")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--deps-only", action="store_true")
    ap.add_argument("--configure", action="store_true")
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    if not args.configure:
        install_deps()
    if args.deps_only:
        return
    in_venv = os.path.abspath(sys.executable) == os.path.abspath(venv_python())
    if not in_venv:
        if not os.path.exists(venv_python()):
            sys.exit("No .venv yet. Run: python install.py --deps-only")
        cmd = [venv_python(), os.path.abspath(__file__), "--configure"]
        if args.no_browser:
            cmd.append("--no-browser")
        sys.exit(subprocess.call(cmd))
    run_setup_page(open_browser=not args.no_browser)


if __name__ == "__main__":
    main()

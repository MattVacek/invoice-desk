#!/usr/bin/env python3
"""Start Invoice Desk and open it in the browser. Run `python install.py` first.

    python start.py               # http://127.0.0.1:5021
    python start.py --port 8080
    python start.py --no-browser
"""
import argparse
import os
import subprocess
import sys
import threading
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = os.path.join(ROOT, ".venv", "Scripts" if os.name == "nt" else "bin",
                  "python.exe" if os.name == "nt" else "python")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 5021)))
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    if not os.path.exists(PY):
        sys.exit("Not installed yet. Run: python install.py")
    if not os.path.exists(os.path.join(ROOT, ".env")):
        sys.exit("No .env yet. Run: python install.py --configure")

    url = f"http://127.0.0.1:{args.port}"
    print(f"[invoice-desk] Running at {url}  (Ctrl+C to stop)", flush=True)
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, [url]).start()
    env = dict(os.environ, PORT=str(args.port))
    try:
        sys.exit(subprocess.call([PY, os.path.join(ROOT, "app.py")], cwd=ROOT, env=env))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

# Instructions for AI assistants installing Invoice Desk

You are helping a person, who may not be technical, install this app on their own computer.
Do as much as you can yourself. Ask them only for what needs a human: approving commands,
installing Python if it's missing, and filling in the setup page.

## Hard rules

1. **Never ask the user to paste an API key or password into the chat.** If they paste one
   anyway, don't repeat it, and tell them to enter it on the setup page instead.
2. **Never read, print, cat or open `.env`**, and never put secrets in commands you run. To
   check whether setup is done, run `python install.py --configure` again or start the app.
   Don't inspect the file.
3. Don't change application code to get the install working. If something fails, report the
   exact error to the user.

## Steps

1. **Find Python 3.10+.** Try `python3 --version`, then `python --version` (on Windows also
   `py -3 --version`). Use whichever works for every command below. If none of them do, the
   user has to install Python:
   - Windows: `winget install Python.Python.3.12`, or python.org/downloads (they must tick
     "Add python.exe to PATH"). Then open a new terminal.
   - macOS: `brew install python` if Homebrew is present, otherwise python.org/downloads.
   - Linux: `sudo apt install python3 python3-venv` (Debian/Ubuntu) or the distro equivalent.
2. **Get the code.** Run `git clone https://github.com/MattVacek/invoice-desk.git`. If git is
   missing, download `https://github.com/MattVacek/invoice-desk/archive/refs/heads/main.zip`
   and unzip it. Ask the user where they want the folder; their home folder is a good default.
3. **Install dependencies:** `python install.py --deps-only` inside the folder. This takes
   about a minute and needs no input.
4. **Run the setup page:** `python install.py --configure`.
   - It opens a browser tab and **blocks until the user saves the form**. Before you run it,
     tell the user what to expect: "A page will open in your browser. Paste your Anthropic API
     key there, choose a login name and password, and press Save."
   - If they have no key yet, send them to https://console.anthropic.com/settings/keys. They
     need an account and a small prepaid credit (about 5 USD is plenty to start).
   - If your command runner has a short timeout, run this step in the background, or ask the
     user to run it in their own terminal.
   - If no browser opens (remote or headless machine), use `--no-browser` and give the user
     the printed `http://127.0.0.1:...` link. It contains a one-time token, which is safe to share
     with them.
   - Success prints `Saved .env: {"ANTHROPIC_API_KEY": "set", ...}`. Those are status flags only.
5. **Start it:** `python start.py`. The app opens at http://127.0.0.1:5021 (`--port` changes it).
   This also blocks while the app runs. Tell the user to sign in with the login they just
   created and to try one of the sample invoices in `fixtures/`.
6. **Tell the user how to start it next time:** open a terminal in the folder and run
   `python start.py`, then close the terminal to stop it.

## If you can't run commands

If you're a chat assistant without a terminal, walk the user through the same steps one at a
time. Give them one command, wait for their output, then continue. Rules 1 and 2 still apply.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `No module named venv` / `ensurepip` (Linux) | `sudo apt install python3-venv`, delete `.venv`, rerun step 3 |
| pip fails building PyMuPDF | Python is too new for the available wheels. Install Python 3.12 and rerun step 3 |
| "Anthropic rejected this key" on the page | The user copied it incompletely, or the key was revoked. Make a new one |
| "došel kredit" in the app | Add credit at console.anthropic.com → Billing |
| Port already in use | `python start.py --port 5022` |
| Model not found error | Set `MODEL_VISION` / `MODEL_TEXT` to current model IDs. Ask the user to edit `.env` (rule 2) |

## Layout

- `app.py` is the whole backend (Flask). `templates/` and `static/` hold the UI (Czech).
- `install.py` and `start.py` are the cross-platform installer and launcher (stdlib only until
  `.venv` exists).
- `data/` holds the user's invoices, database and log. It's created on first run and gitignored.
- Tests: `.venv/bin/python -m pytest` (Windows: `.venv\Scripts\python -m pytest`). They need
  no API key.

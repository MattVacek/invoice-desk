# Invoice Desk

Drop in a PDF or a photo of an invoice and get a searchable record: supplier, customer, IČO/DIČ,
amount, VAT, currency, dates and payment reference. You check the extracted text against the
original before anything is saved.

It runs on your own computer. Invoices, the database and logs stay in the `data/` folder. The
only thing that leaves your machine is the invoice content, sent to Anthropic's Claude for the
extraction step.

The interface is in Czech and built around Czech invoices (DPH, IČO/DIČ, variabilní symbol,
ČNB exchange rates), but it reads invoices in English, German and other languages too.

## What it does

- **Upload**, one or many invoices at once (PDF, PNG, JPG, WEBP).
- **Extraction.** Text PDFs are read directly. Scans and photos go to Claude's vision model.
  One call returns the transcribed text plus structured fields.
- **Review** each invoice next to its original, edit any field, then save.
- **Faktury:** search and filter by text, supplier, paid/unpaid, currency and date range,
  mark invoices as paid (overdue ones are flagged), and export to CSV.
- **Přehled:** spend by month, currency and supplier. Foreign currencies are converted to CZK
  at the ČNB rate for the invoice date.
- **Dodavatelé:** every supplier with IČO/DIČ, invoice count, and first and last invoice.

## Install

**The easy way: ask an AI assistant.** Give an assistant that can run commands on your
computer (Claude Code, Claude desktop, Cursor, Codex and similar) this message:

> Install https://github.com/MattVacek/invoice-desk on my computer. Follow its AGENTS.md.

It installs everything and then opens a small setup page in your browser. **You type your API
key and password there, not in the chat.** They go straight into the `.env` file on your
computer and never pass through the conversation.

**By hand.** You need [Python 3.10+](https://www.python.org/downloads/) and an
[Anthropic API key](https://console.anthropic.com/settings/keys) with a few dollars of credit.

```bash
git clone https://github.com/MattVacek/invoice-desk.git
cd invoice-desk
python install.py      # macOS/Linux may need: python3 install.py
python start.py        # opens http://127.0.0.1:5021
```

No git? Download the ZIP from the green **Code** button on GitHub, unzip it, and run the same
two commands inside the folder.

## Costs

The app is free (MIT). Extraction is billed by Anthropic to your API key: roughly a cent or
two per invoice page with the default models. Check current prices on anthropic.com.

## Settings

`install.py` writes `.env`. You can also edit it by hand. See `.env.example`.

| Variable | Default | What it does |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | Your key. Required. |
| `APP_USERNAME` / `APP_PASSWORD_HASH` | `admin` / — | Login. Run `python install.py --configure` to change it. |
| `SECRET_KEY` | generated | Signs login sessions. |
| `PORT` | `5021` | Local port. |
| `DATA_DIR` | `./data` | Where invoices, the database and logs are kept. |
| `MODEL_VISION` / `MODEL_TEXT` | `claude-sonnet-5-5` / `claude-haiku-5-5` | Change these if Anthropic retires a model. |

## Privacy and security

- The app listens on `127.0.0.1` only, so other devices on your network can't reach it.
  Putting it on the internet needs a proper server setup, which this repo does not cover.
- Anthropic does not train on API content by default. If you process other people's personal
  data, read Anthropic's data processing terms first.
- The setup page keeps your key out of the chat. An assistant with file access could still
  open `.env` afterwards. AGENTS.md tells it not to, but that is an instruction, not a lock.

## Development

```bash
.venv/bin/python -m pytest          # Windows: .venv\Scripts\python -m pytest
```

Tests mock the Claude API, so they need no key. Sample invoices are in `fixtures/`
(regenerate them with `python fixtures/generate_fixtures.py`).

Stack: Flask, SQLite, PyPDF and PyMuPDF, plain HTML/CSS/JS.

## Licence

MIT. Made by [Matyáš Vacek](https://matyasvacek.cz).

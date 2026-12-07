import base64
import csv
import io
import json
import logging
import os
import secrets
import sqlite3
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

from dotenv import load_dotenv
from flask import (
    Flask,
    Response,
    current_app,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from pypdf import PdfReader
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

import anthropic

ASSET_VERSION = int(datetime.now().timestamp())

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR") or os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
DB_PATH = os.path.join(DATA_DIR, "invoices.db")
LOG_PATH = os.path.join(DATA_DIR, "app.log")

os.makedirs(UPLOAD_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.FileHandler(LOG_PATH, encoding="utf-8"), logging.StreamHandler()],
)
logger = logging.getLogger("faktury")

app = Flask(__name__)
app.config["DB_PATH"] = os.environ.get("DB_PATH", DB_PATH)

app.secret_key = os.environ.get("SECRET_KEY")
if not app.secret_key:
    app.secret_key = secrets.token_hex(32)
    logger.warning(
        "SECRET_KEY not set - using a random key generated at startup. "
        "Sessions will not survive a restart; set SECRET_KEY in .env before deploying."
    )

APP_USERNAME = os.environ.get("APP_USERNAME", "admin")
APP_PASSWORD_HASH = os.environ.get("APP_PASSWORD_HASH")
if not APP_PASSWORD_HASH:
    APP_PASSWORD_HASH = generate_password_hash("changeme")
    logger.warning(
        "APP_PASSWORD_HASH not set - login is using the insecure default password "
        "'changeme'. Generate a real hash with "
        "`python -c \"from werkzeug.security import generate_password_hash as g; print(g('your-password'))\"` "
        "and set APP_PASSWORD_HASH in .env before deploying."
    )

client = anthropic.Anthropic()

# Override in .env if these model IDs are retired.
MODEL_VISION = os.environ.get("MODEL_VISION", "claude-sonnet-5-5")
MODEL_TEXT = os.environ.get("MODEL_TEXT", "claude-haiku-5-5")

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DB_PATH"])
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(db_path=None):
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS invoices (
            id TEXT PRIMARY KEY,
            created_at TEXT,
            original_filename TEXT,
            stored_filename TEXT,
            raw_text TEXT,
            dodavatel_nazev TEXT,
            dodavatel_ico TEXT,
            dodavatel_dic TEXT,
            odberatel_nazev TEXT,
            odberatel_ico TEXT,
            odberatel_dic TEXT,
            jazyk TEXT,
            castka REAL,
            mena TEXT,
            variabilni_symbol TEXT,
            datum_vystaveni TEXT,
            datum_splatnosti TEXT,
            popis TEXT,
            extraction_method TEXT,
            zaplaceno INTEGER DEFAULT 0,
            supplier_id TEXT,
            castka_czk REAL,
            castka_dph REAL,
            datum_zdanitelneho_plneni TEXT,
            extraction_status TEXT DEFAULT 'ok',
            extraction_note TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS suppliers (
            id TEXT PRIMARY KEY,
            nazev TEXT,
            ico TEXT,
            dic TEXT,
            first_seen TEXT,
            last_seen TEXT
        )
        """
    )
    for statement in (
        "ALTER TABLE invoices ADD COLUMN zaplaceno INTEGER DEFAULT 0",
        "ALTER TABLE invoices ADD COLUMN supplier_id TEXT",
        "ALTER TABLE invoices ADD COLUMN castka_czk REAL",
        "ALTER TABLE invoices ADD COLUMN castka_dph REAL",
        "ALTER TABLE invoices ADD COLUMN datum_zdanitelneho_plneni TEXT",
        "ALTER TABLE invoices ADD COLUMN extraction_status TEXT DEFAULT 'ok'",
        "ALTER TABLE invoices ADD COLUMN extraction_note TEXT",
    ):
        try:
            conn.execute(statement)
        except sqlite3.OperationalError:
            pass  # column already exists
    conn.execute("CREATE INDEX IF NOT EXISTS idx_invoices_supplier_id ON invoices(supplier_id)")
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_suppliers_ico ON suppliers(ico) WHERE ico != ''"
    )
    conn.commit()
    conn.close()


def find_or_create_supplier(db, nazev, ico, dic):
    """Match a supplier by IČO first, then DIČ, then exact name; create one if none match.

    Returns the supplier id, or None if no identifying info was given at all.
    """
    nazev = (nazev or "").strip()
    ico = (ico or "").strip()
    dic = (dic or "").strip()
    if not nazev and not ico and not dic:
        return None

    row = None
    if ico:
        row = db.execute("SELECT id FROM suppliers WHERE ico = ?", (ico,)).fetchone()
    if row is None and dic:
        row = db.execute("SELECT id FROM suppliers WHERE dic = ?", (dic,)).fetchone()
    if row is None and nazev:
        row = db.execute("SELECT id FROM suppliers WHERE nazev = ?", (nazev,)).fetchone()

    now = datetime.now(timezone.utc).isoformat()
    if row is not None:
        supplier_id = row["id"]
        db.execute(
            """
            UPDATE suppliers SET last_seen = ?,
                ico = CASE WHEN ico = '' THEN ? ELSE ico END,
                dic = CASE WHEN dic = '' THEN ? ELSE dic END
            WHERE id = ?
            """,
            (now, ico, dic, supplier_id),
        )
        return supplier_id

    supplier_id = str(uuid.uuid4())
    db.execute(
        "INSERT INTO suppliers (id, nazev, ico, dic, first_seen, last_seen) VALUES (?, ?, ?, ?, ?, ?)",
        (supplier_id, nazev, ico, dic, now, now),
    )
    return supplier_id


CNB_RATE_URL = "https://www.cnb.cz/cs/financni_trhy/devizovy_trh/kurzy_devizoveho_trhu/denni_kurz.txt"


def fetch_cnb_rate(date_str):
    """Fetches the ČNB daily exchange-rate list for date_str ("YYYY-MM-DD").

    Returns {currency_code: rate_per_one_unit_in_CZK}, e.g. {"EUR": 24.74}.
    Returns {} on any network/parse failure or if the date has no published
    rates (ČNB only publishes on business days) - callers must treat that as
    "conversion unavailable," not an error, so saving an invoice is never
    blocked by an FX lookup failure.
    """
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
    except (ValueError, TypeError):
        dt = datetime.now(timezone.utc)
    cnb_date = dt.strftime("%d.%m.%Y")
    url = f"{CNB_RATE_URL}?date={cnb_date}"

    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            text = resp.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError, OSError):
        logger.warning("Could not fetch CNB exchange rates for %s", cnb_date, exc_info=True)
        return {}

    rates = {}
    lines = text.strip().splitlines()
    for line in lines[2:]:  # first two lines are the date and a header row
        parts = line.split("|")
        if len(parts) != 5:
            continue
        _country, _currency, amount, code, rate = parts
        try:
            rates[code.strip().upper()] = float(rate.replace(",", ".")) / float(amount)
        except (ValueError, ZeroDivisionError):
            continue
    return rates


def convert_to_czk(castka, mena, datum_vystaveni):
    """Best-effort CZK-equivalent of castka using the ČNB rate for datum_vystaveni.

    Returns None (not 0) when conversion isn't possible - a missing value
    means "not converted," never "worth nothing."
    """
    mena = (mena or "").strip().upper()
    if not mena or castka is None:
        return None
    if mena == "CZK":
        return round(castka, 2)
    rates = fetch_cnb_rate(datum_vystaveni or "")
    rate = rates.get(mena)
    if rate is None:
        return None
    return round(castka * rate, 2)


def allowed_file(filename):
    ext = os.path.splitext(filename)[1].lower()
    return ext in ALLOWED_EXTENSIONS


def try_direct_text_extraction(filepath):
    """Attempt direct text extraction from a PDF. Returns text or None if unusable."""
    if not filepath.lower().endswith(".pdf"):
        return None
    try:
        reader = PdfReader(filepath)
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
        meaningful = "".join(text.split())
        if len(meaningful) < 20:
            return None
        return text
    except Exception:
        logger.exception("Direct PDF text extraction failed for %s", filepath)
        return None


def render_pdf_to_images(filepath, dpi=150):
    """Render each page of a PDF to a PNG image, return list of base64 strings."""
    import pymupdf as fitz  # PyMuPDF

    images_b64 = []
    doc = fitz.open(filepath)
    zoom = dpi / 72
    matrix = fitz.Matrix(zoom, zoom)
    for page in doc:
        pix = page.get_pixmap(matrix=matrix)
        img_bytes = pix.tobytes("png")
        images_b64.append(base64.standard_b64encode(img_bytes).decode("utf-8"))
    doc.close()
    return images_b64


def image_file_to_b64(filepath):
    with open(filepath, "rb") as f:
        return base64.standard_b64encode(f.read()).decode("utf-8")


def media_type_for(filepath):
    ext = os.path.splitext(filepath)[1].lower()
    return {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    }.get(ext, "image/png")


EXTRACTION_PROMPT_TEMPLATE = """You are an expert invoice-processing assistant for a small business. \
You will be shown one invoice (as one or more images, in page order). The invoice may be in \
Czech, English, or another language, and may be for goods, parts, services, subscriptions, \
freight or anything else a business buys.

Today's actual date is __CURRENT_DATE__. Use this as the real current date for any judgement about \
whether a date on the invoice is plausible - do not rely on your own internal assumptions about \
what "today" is.

Return ONLY a single JSON object (no markdown fences, no commentary) with this exact shape:

{
  "raw_text": "the full text of the invoice, transcribed as faithfully as possible, preserving line breaks with \\n",
  "dodavatel": {"nazev": "", "ico": "", "dic": ""},
  "odberatel": {"nazev": "", "ico": "", "dic": ""},
  "jazyk": "detected language, e.g. cs, en, de",
  "castka": 0.0,
  "mena": "the currency actually printed on the invoice, e.g. CZK, EUR, USD, GBP - do not assume CZK",
  "variabilni_symbol": "",
  "datum_vystaveni": "YYYY-MM-DD or empty string if not present",
  "datum_splatnosti": "YYYY-MM-DD or empty string if not present",
  "castka_dph": 0.0,
  "datum_zdanitelneho_plneni": "YYYY-MM-DD or empty string if not present",
  "popis": "a short note phrased the way a person would later search for this invoice",
  "extraction_status": "ok",
  "extraction_note": ""
}

Rules:
- dodavatel = the supplier/seller/issuer of the invoice. odberatel = the customer/buyer it is billed to.
- ico/dic = any business identifier (IČO, DIČ, VAT ID, Tax ID, company registration number, etc.) - use empty string if none present, for either party.
- castka = the full invoice value including VAT ("Celkem s DPH" / "Celkem včetně DPH" / the grand total line), as a plain number (no currency symbol, no thousands separator). This is the invoice's total value, NOT the remaining balance owed - if the invoice shows it was already partly or fully paid via advance payments/deposits ("záloha", "uhrazeno na zálohách") and separately states a lower or zero "k úhradě" (amount still due), still report the full invoice total here, not the outstanding balance.
- variabilni_symbol = payment reference / variable symbol if present, else empty string.
- datum_vystaveni = issue date. datum_splatnosti = due date. These are DIFFERENT fields - do not conflate them, and leave one empty if only the other is present.
- castka_dph = the VAT/DPH amount shown on the invoice, as a plain number. Use 0.0 if the invoice has no VAT or the amount isn't determinable.
- datum_zdanitelneho_plneni = DUZP / "date of taxable supply" (the date the goods/service were actually supplied or delivered for tax purposes). This can legally differ from datum_vystaveni (the issue date) - look for it specifically, don't just copy datum_vystaveni. Use empty string if not present.
- popis: infer what the invoice is actually about. If it's identifiable as a car part, service, or vehicle, phrase it as a future search aid, e.g. "Faktura z roku 2026, přední nárazník pro Porsche 911, cca 5000 EUR." If the invoice is a generic business expense (office supplies, software, generic services), just describe it plainly and don't force a car-part narrative onto it. Write popis in the same language as the invoice when practical, otherwise Czech or English.
- extraction_status must be one of "ok", "unreadable", or "suspicious":
  - "ok" - the document was readable and the extracted fields look plausible. This is the default.
  - "unreadable" - the image/text is too degraded, blurry, cropped, or garbled to extract meaningful fields from.
  - "suspicious" - the document is readable, but something about its contents looks wrong, inconsistent, or implausible (e.g. amounts that don't add up, a date far in the future or past RELATIVE TO TODAY'S ACTUAL DATE (given above) - do not use your own assumptions about what the current date is, use the date explicitly provided in this prompt -, mismatched currency and amount formatting, signs of tampering).
  - When extraction_status is anything other than "ok", extraction_note MUST explain why in plain language - this note is shown directly to the end user, so make it specific and useful (e.g. "Strana 2 je nečitelná, částka DPH nebyla dohledatelna." ). When extraction_status is "ok", extraction_note should be an empty string.
- If a field cannot be determined, use an empty string (or 0.0 for castka/castka_dph) - never omit a key.
- Respond with raw JSON only.
"""


def build_extraction_prompt():
    """Build the extraction prompt with today's actual date interpolated, computed fresh per
    call (not baked in at import time) so long-running processes don't send a stale date."""
    current_date = datetime.now().strftime("%Y-%m-%d")
    return EXTRACTION_PROMPT_TEMPLATE.replace("__CURRENT_DATE__", current_date)


def extract_via_vision(image_b64_list, media_type="image/png"):
    """Send images to Claude vision in a single call, get back raw_text + structured fields."""
    content = []
    for img_b64 in image_b64_list:
        content.append(
            {
                "type": "image",
                "source": {"type": "base64", "media_type": media_type, "data": img_b64},
            }
        )
    content.append({"type": "text", "text": build_extraction_prompt()})

    response = client.messages.create(
        model=MODEL_VISION,
        max_tokens=4096,
        messages=[{"role": "user", "content": content}],
    )

    text_block = next((b.text for b in response.content if b.type == "text"), "")
    cleaned = text_block.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned
        if cleaned.endswith("```"):
            cleaned = cleaned.rsplit("```", 1)[0]
        cleaned = cleaned.strip()
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        logger.error("Failed to parse Claude JSON response: %s", text_block[:2000])
        raise

    return data


def extract_structured_from_text(raw_text):
    """Second-pass structured extraction from already-known raw text (fallback path is skipped
    when vision already gave us structured fields, but kept for the direct-text-extraction path)."""
    prompt = build_extraction_prompt() + "\n\nHere is the invoice's raw text (already extracted):\n\n" + raw_text
    response = client.messages.create(
        model=MODEL_TEXT,
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
    )
    text_block = next((b.text for b in response.content if b.type == "text"), "")
    cleaned = text_block.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned
        if cleaned.endswith("```"):
            cleaned = cleaned.rsplit("```", 1)[0]
        cleaned = cleaned.strip()
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()
    data = json.loads(cleaned)
    return data


def describe_anthropic_error(exc):
    """Turn an Anthropic API exception into a Czech message the user can act on."""
    message = str(exc)
    if "credit balance" in message.lower():
        return (
            "Doklad se nepodařilo zpracovat, protože AI službě (Anthropic) došel kredit. "
            "Doplňte kredit na console.anthropic.com (Plans & Billing) a zkuste to znovu."
        )
    if isinstance(exc, anthropic.RateLimitError):
        return (
            "AI služba je momentálně vytížená (příliš mnoho požadavků najednou). "
            "Zkuste to prosím za chvíli znovu, případně nahrávejte faktury po menších dávkách."
        )
    if isinstance(exc, (anthropic.APIConnectionError, anthropic.APITimeoutError)):
        return "Nepodařilo se spojit s AI službou. Zkontrolujte připojení k internetu a zkuste to znovu."
    return "Extrakce se nezdařila (chyba AI služby). Zkuste to prosím znovu za chvíli."


def sanity_check_fields(castka, castka_dph, extraction_status, extraction_note):
    """Deterministic backstop over the model's own extraction_status/extraction_note.

    The model decides for itself whether a document looks "suspicious", but a wrong
    castka/castka_dph combination (e.g. the derived Zaklad = castka - castka_dph coming
    out negative) should never be able to sail through silently just because the model
    didn't flag it - this check fires independent of what the model said, so it also
    covers future models/prompt regressions, not just today's failure mode.
    """
    problems = []
    if castka < 0:
        problems.append("Celková částka (castka) vyšla záporná.")
    if castka_dph < 0:
        problems.append("Částka DPH vyšla záporná.")
    zaklad = castka - castka_dph
    if zaklad < 0:
        problems.append(
            f"Základ (celkem bez DPH) vychází záporně ({zaklad:.2f}) - částka DPH je "
            "vyšší než celková částka, zkontrolujte prosím obě hodnoty na faktuře."
        )

    if not problems:
        return extraction_status, extraction_note

    status = "suspicious" if extraction_status == "ok" else extraction_status
    note = " ".join(problems)
    if extraction_note:
        note = f"{extraction_note} {note}"
    return status, note


@app.before_request
def require_login():
    if request.endpoint in ("login", "static") or request.path.startswith("/static/"):
        return None
    if session.get("authenticated"):
        return None
    if request.path.startswith("/api/"):
        return jsonify({"error": "Unauthorized"}), 401
    return redirect(url_for("login", next=request.path))


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        if username == APP_USERNAME and check_password_hash(APP_PASSWORD_HASH, password):
            session["authenticated"] = True
            session.permanent = True
            next_url = request.args.get("next") or url_for("index")
            return redirect(next_url)
        error = "Nesprávné jméno nebo heslo."
    return render_template("login.html", error=error, asset_version=ASSET_VERSION)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
def index():
    return render_template("index.html", asset_version=ASSET_VERSION)


@app.route("/api/upload", methods=["POST"])
def upload():
    if "file" not in request.files:
        return jsonify({"error": "Nebyl nahrán žádný soubor."}), 400
    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "Nebyl nahrán žádný soubor."}), 400
    if not allowed_file(file.filename):
        return jsonify({"error": "Nepodporovaný formát souboru. Použijte PDF, PNG, JPG nebo WEBP."}), 400

    invoice_id = str(uuid.uuid4())
    ext = os.path.splitext(file.filename)[1].lower()
    stored_filename = f"{invoice_id}{ext}"
    filepath = os.path.join(UPLOAD_DIR, stored_filename)
    file.save(filepath)

    logger.info("Uploaded file saved: %s (original: %s)", stored_filename, file.filename)

    try:
        # Always use the vision model (MODEL_VISION/Sonnet) here, even for PDFs where
        # try_direct_text_extraction() would succeed. The faster direct-text path (Haiku,
        # via extract_structured_from_text) has produced reproducible DPH-amount misreads
        # in the field; Sonnet's vision path is measurably more accurate (see CLAUDE.md).
        # This is a correctness fix, not a style choice - don't "simplify" it back to the
        # text-first branch without re-running that accuracy comparison.
        # extract_structured_from_text/try_direct_text_extraction are kept for
        # scripts/backfill_dph_dzp.py (re-extracting invoices originally saved via the old
        # text path) and for tests - do not remove them.
        logger.info("Using vision extraction for %s", stored_filename)
        if ext == ".pdf":
            images = render_pdf_to_images(filepath)
            media_type = "image/png"
        else:
            images = [image_file_to_b64(filepath)]
            media_type = media_type_for(filepath)
        data = extract_via_vision(images, media_type=media_type)
        method = "vision"

    except anthropic.AnthropicError as exc:
        logger.exception("Claude API error during extraction for %s", stored_filename)
        return jsonify({"error": describe_anthropic_error(exc)}), 503
    except Exception:
        logger.exception("Extraction failed for %s", stored_filename)
        return jsonify({"error": "Extrakce se nezdařila. Zkuste to prosím znovu za chvíli."}), 500

    castka = float(data.get("castka") or 0.0)
    castka_dph = float(data.get("castka_dph") or 0.0)
    extraction_status, extraction_note = sanity_check_fields(
        castka, castka_dph, data.get("extraction_status") or "ok", data.get("extraction_note", "")
    )

    result = {
        "invoice_id": invoice_id,
        "stored_filename": stored_filename,
        "original_filename": file.filename,
        "raw_text": data.get("raw_text", ""),
        "extraction_method": method,
        "fields": {
            "dodavatel": data.get("dodavatel", {}),
            "odberatel": data.get("odberatel", {}),
            "jazyk": data.get("jazyk", ""),
            "castka": castka,
            "mena": data.get("mena", ""),
            "variabilni_symbol": data.get("variabilni_symbol", ""),
            "datum_vystaveni": data.get("datum_vystaveni", ""),
            "datum_splatnosti": data.get("datum_splatnosti", ""),
            "castka_dph": castka_dph,
            "datum_zdanitelneho_plneni": data.get("datum_zdanitelneho_plneni", ""),
            "popis": data.get("popis", ""),
            "extraction_status": extraction_status,
            "extraction_note": extraction_note,
        },
    }
    return jsonify(result)


@app.route("/api/save", methods=["POST"])
def save_invoice():
    payload = request.get_json(force=True)
    invoice_id = payload.get("invoice_id") or str(uuid.uuid4())
    fields = payload.get("fields", {})
    dodavatel = fields.get("dodavatel", {}) or {}
    odberatel = fields.get("odberatel", {}) or {}

    db = get_db()
    supplier_id = find_or_create_supplier(
        db, dodavatel.get("nazev", ""), dodavatel.get("ico", ""), dodavatel.get("dic", "")
    )
    castka = float(fields.get("castka") or 0.0)
    mena = fields.get("mena", "")
    castka_czk = convert_to_czk(castka, mena, fields.get("datum_vystaveni", ""))
    castka_dph = fields.get("castka_dph")
    castka_dph = float(castka_dph) if castka_dph not in (None, "") else None
    extraction_status = fields.get("extraction_status") or "ok"
    db.execute(
        """
        INSERT OR REPLACE INTO invoices (
            id, created_at, original_filename, stored_filename, raw_text,
            dodavatel_nazev, dodavatel_ico, dodavatel_dic,
            odberatel_nazev, odberatel_ico, odberatel_dic,
            jazyk, castka, mena, variabilni_symbol,
            datum_vystaveni, datum_splatnosti, popis, extraction_method,
            supplier_id, castka_czk, castka_dph, datum_zdanitelneho_plneni,
            extraction_status, extraction_note
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            invoice_id,
            datetime.now(timezone.utc).isoformat(),
            payload.get("original_filename", ""),
            payload.get("stored_filename", ""),
            payload.get("raw_text", ""),
            dodavatel.get("nazev", ""),
            dodavatel.get("ico", ""),
            dodavatel.get("dic", ""),
            odberatel.get("nazev", ""),
            odberatel.get("ico", ""),
            odberatel.get("dic", ""),
            fields.get("jazyk", ""),
            castka,
            mena,
            fields.get("variabilni_symbol", ""),
            fields.get("datum_vystaveni", ""),
            fields.get("datum_splatnosti", ""),
            fields.get("popis", ""),
            payload.get("extraction_method", ""),
            supplier_id,
            castka_czk,
            castka_dph,
            fields.get("datum_zdanitelneho_plneni", ""),
            extraction_status,
            fields.get("extraction_note", ""),
        ),
    )
    db.commit()
    logger.info("Invoice saved to DB: %s", invoice_id)

    row = db.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
    return jsonify({"invoice": dict(row)})


def build_invoice_filter(args):
    """Turns request query params into a (where_sql, params) pair for the invoices table.

    Supported params: supplier (supplier id), paid ("true"/"false"), mena (currency,
    exact match), date_from/date_to (against datum_vystaveni, inclusive, "YYYY-MM-DD"),
    q (free-text match against popis, raw_text, dodavatel_nazev).
    """
    clauses = []
    params = []

    supplier = args.get("supplier")
    if supplier:
        clauses.append("supplier_id = ?")
        params.append(supplier)

    paid = args.get("paid")
    if paid is not None and paid != "":
        clauses.append("zaplaceno = ?")
        params.append(1 if paid.lower() in ("1", "true", "yes") else 0)

    mena = args.get("mena")
    if mena:
        clauses.append("mena = ?")
        params.append(mena)

    date_from = args.get("date_from")
    if date_from:
        clauses.append("datum_vystaveni >= ?")
        params.append(date_from)

    date_to = args.get("date_to")
    if date_to:
        clauses.append("datum_vystaveni <= ?")
        params.append(date_to)

    q = args.get("q")
    if q:
        like = f"%{q}%"
        clauses.append("(popis LIKE ? OR raw_text LIKE ? OR dodavatel_nazev LIKE ?)")
        params.extend([like, like, like])

    where_sql = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return where_sql, params


@app.route("/api/invoices", methods=["GET"])
def list_invoices():
    db = get_db()
    where_sql, params = build_invoice_filter(request.args)
    rows = db.execute(
        f"SELECT * FROM invoices{where_sql} ORDER BY created_at DESC", params
    ).fetchall()
    return jsonify({"invoices": [dict(r) for r in rows]})


@app.route("/api/invoices/<invoice_id>/document", methods=["GET"])
def get_invoice_document(invoice_id):
    db = get_db()
    row = db.execute(
        "SELECT stored_filename FROM invoices WHERE id = ?", (invoice_id,)
    ).fetchone()
    if row is None or not row["stored_filename"]:
        return jsonify({"error": "Dokument nebyl nalezen."}), 404
    stored_filename = row["stored_filename"]
    filepath = os.path.join(UPLOAD_DIR, stored_filename)
    if not os.path.isfile(filepath):
        return jsonify({"error": "Dokument nebyl nalezen."}), 404
    return send_from_directory(UPLOAD_DIR, stored_filename)


@app.route("/api/invoices/export.csv", methods=["GET"])
def export_invoices_csv():
    db = get_db()
    where_sql, params = build_invoice_filter(request.args)
    rows = db.execute(
        f"SELECT * FROM invoices{where_sql} ORDER BY created_at DESC", params
    ).fetchall()

    output = io.StringIO()
    if rows:
        fieldnames = [key for key in rows[0].keys() if key != "raw_text"]
    else:
        fieldnames = [
            "id", "created_at", "original_filename", "stored_filename",
            "dodavatel_nazev", "dodavatel_ico", "dodavatel_dic",
            "odberatel_nazev", "odberatel_ico", "odberatel_dic",
            "jazyk", "castka", "mena", "variabilni_symbol",
            "datum_vystaveni", "datum_splatnosti", "castka_dph",
            "datum_zdanitelneho_plneni", "popis", "extraction_method",
            "zaplaceno", "supplier_id",
        ]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        row_dict = {key: value for key, value in dict(row).items() if key != "raw_text"}
        writer.writerow(row_dict)

    response = Response(output.getvalue(), mimetype="text/csv")
    response.headers["Content-Disposition"] = "attachment; filename=faktury_export.csv"
    return response


@app.route("/api/suppliers", methods=["GET"])
def list_suppliers():
    db = get_db()
    rows = db.execute(
        """
        SELECT s.id, s.nazev, s.ico, s.dic, s.first_seen, s.last_seen,
               COUNT(i.id) AS invoice_count,
               SUM(i.castka) AS celkem,
               SUM(i.castka_dph) AS celkem_dph
        FROM suppliers s
        LEFT JOIN invoices i ON i.supplier_id = s.id
        GROUP BY s.id
        ORDER BY s.nazev COLLATE NOCASE
        """
    ).fetchall()
    return jsonify({"suppliers": [dict(r) for r in rows]})


@app.route("/api/dashboard", methods=["GET"])
def dashboard():
    db = get_db()

    # by_supplier supports the same date_from/date_to params (inclusive, against
    # datum_vystaveni) as build_invoice_filter() for /api/invoices, so the
    # Top dodavatelé chart's time-range control matches the rest of the app's
    # filter semantics. No params = all-time (previous behavior unchanged).
    supplier_clauses = []
    supplier_params = []
    date_from = request.args.get("date_from")
    if date_from:
        supplier_clauses.append("i.datum_vystaveni >= ?")
        supplier_params.append(date_from)
    date_to = request.args.get("date_to")
    if date_to:
        supplier_clauses.append("i.datum_vystaveni <= ?")
        supplier_params.append(date_to)
    supplier_where = ("WHERE " + " AND ".join(supplier_clauses)) if supplier_clauses else ""

    by_supplier = db.execute(
        f"""
        SELECT s.id AS supplier_id, s.nazev AS supplier_nazev, i.mena, SUM(i.castka) AS total,
               COUNT(i.id) AS invoice_count
        FROM invoices i
        LEFT JOIN suppliers s ON s.id = i.supplier_id
        {supplier_where}
        GROUP BY i.supplier_id, i.mena
        ORDER BY total DESC
        """,
        supplier_params,
    ).fetchall()

    # by_currency supports the same optional date_from/date_to params (inclusive, against
    # datum_vystaveni) as by_supplier above, for a later frontend time filter on this table.
    # No params = all-time (previous behavior unchanged).
    currency_clauses = []
    currency_params = []
    if date_from:
        currency_clauses.append("datum_vystaveni >= ?")
        currency_params.append(date_from)
    if date_to:
        currency_clauses.append("datum_vystaveni <= ?")
        currency_params.append(date_to)
    currency_where = ("WHERE " + " AND ".join(currency_clauses)) if currency_clauses else ""

    by_currency = db.execute(
        f"""
        SELECT mena, SUM(castka) AS total, COUNT(*) AS invoice_count
        FROM invoices
        {currency_where}
        GROUP BY mena
        """,
        currency_params,
    ).fetchall()

    # total_dph sums the raw castka_dph per month (no CZK-equivalent DPH column
    # exists yet, unlike castka/castka_czk) — mixed-currency DPH totals, same
    # caveat as summing castka across currencies elsewhere in this endpoint.
    by_month_czk = db.execute(
        """
        SELECT substr(datum_vystaveni, 1, 7) AS month, SUM(castka_czk) AS total_czk,
               SUM(castka_dph) AS total_dph,
               COUNT(*) AS invoice_count, SUM(CASE WHEN castka_czk IS NULL THEN 1 ELSE 0 END) AS unconverted_count
        FROM invoices
        WHERE datum_vystaveni != ''
        GROUP BY month
        ORDER BY month DESC
        """
    ).fetchall()

    return jsonify(
        {
            "by_supplier": [dict(r) for r in by_supplier],
            "by_currency": [dict(r) for r in by_currency],
            "by_month_czk": [dict(r) for r in by_month_czk],
        }
    )


@app.route("/api/invoices/<invoice_id>/paid", methods=["POST"])
def set_paid(invoice_id):
    payload = request.get_json(force=True)
    zaplaceno = 1 if payload.get("zaplaceno") else 0
    db = get_db()
    db.execute("UPDATE invoices SET zaplaceno = ? WHERE id = ?", (zaplaceno, invoice_id))
    db.commit()
    logger.info("Invoice %s marked as %s", invoice_id, "zaplaceno" if zaplaceno else "nezaplaceno")
    return jsonify({"status": "ok"})


@app.route("/api/invoices/<invoice_id>", methods=["DELETE"])
def delete_invoice(invoice_id):
    db = get_db()
    row = db.execute("SELECT id FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
    if row is None:
        return jsonify({"error": "Faktura nebyla nalezena."}), 404
    db.execute("DELETE FROM invoices WHERE id = ?", (invoice_id,))
    db.commit()
    logger.info("Invoice deleted: %s", invoice_id)
    return jsonify({"status": "ok"})


@app.route("/api/invoices/delete_all", methods=["POST"])
def delete_all():
    db = get_db()
    db.execute("DELETE FROM invoices")
    db.execute("DELETE FROM suppliers")
    db.commit()
    logger.info("ALL INVOICE AND SUPPLIER RECORDS DELETED by user request.")
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    init_db(app.config["DB_PATH"])
    port = int(os.environ.get("PORT", 5021))
    debug = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    app.run(debug=debug, host="127.0.0.1", port=port)

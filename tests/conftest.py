import os
import sys

os.environ.setdefault("ANTHROPIC_API_KEY", "test-dummy-key-not-real")
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-real")
os.environ.setdefault("APP_USERNAME", "test-admin")

import pytest
from werkzeug.security import generate_password_hash

TEST_PASSWORD = "test-password"
os.environ.setdefault("APP_PASSWORD_HASH", generate_password_hash(TEST_PASSWORD))

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import app as app_module

FAKE_CNB_RATES = {"EUR": 25.0, "USD": 23.0, "GBP": 29.0}


def _fake_fetch_cnb_rate(date_str):
    return dict(FAKE_CNB_RATES)


@pytest.fixture()
def raw_client(tmp_path, monkeypatch):
    """Flask test client wired to a throwaway SQLite DB, NOT logged in.

    Use this for auth tests. Everything else should use `client` below.
    """
    db_path = str(tmp_path / "test_invoices.db")
    app_module.app.config["DB_PATH"] = db_path
    app_module.app.config["TESTING"] = True
    app_module.init_db(db_path)

    monkeypatch.setattr(app_module, "UPLOAD_DIR", str(tmp_path / "uploads"))
    os.makedirs(app_module.UPLOAD_DIR, exist_ok=True)
    monkeypatch.setattr(app_module, "fetch_cnb_rate", _fake_fetch_cnb_rate)

    with app_module.app.test_client() as test_client:
        yield test_client


@pytest.fixture()
def client(raw_client):
    """Same as raw_client, but already logged in - the default fixture for most tests."""
    resp = raw_client.post(
        "/login", data={"username": app_module.APP_USERNAME, "password": TEST_PASSWORD}
    )
    assert resp.status_code == 302
    return raw_client


@pytest.fixture()
def stub_extraction(monkeypatch):
    """Replaces the Claude-backed extraction calls with a deterministic fake.

    Use this in any test that exercises /api/upload without wanting a real
    Anthropic API call. Returns the fake payload so a test can assert on it.
    """
    fake_data = {
        "raw_text": "FAKTURA\nDodavatel: Test Dodavatel s.r.o.\nCastka: 1000 CZK",
        "dodavatel": {"nazev": "Test Dodavatel s.r.o.", "ico": "12345678", "dic": "CZ12345678"},
        "odberatel": {"nazev": "Vzorová firma s.r.o.", "ico": "24601203", "dic": "CZ24601203"},
        "jazyk": "cs",
        "castka": 1000.0,
        "mena": "CZK",
        "variabilni_symbol": "20260001",
        "datum_vystaveni": "2026-01-10",
        "datum_splatnosti": "2026-01-24",
        "castka_dph": 210.0,
        "datum_zdanitelneho_plneni": "2026-01-08",
        "popis": "Testovaci faktura.",
        "extraction_status": "ok",
        "extraction_note": "",
    }

    def fake_extract_via_vision(image_b64_list, media_type="image/png"):
        return dict(fake_data)

    def fake_extract_structured_from_text(raw_text):
        data = dict(fake_data)
        data["raw_text"] = raw_text
        return data

    monkeypatch.setattr(app_module, "extract_via_vision", fake_extract_via_vision)
    monkeypatch.setattr(app_module, "extract_structured_from_text", fake_extract_structured_from_text)
    return fake_data

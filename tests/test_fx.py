import app as app_module


def test_convert_czk_to_czk_is_identity():
    assert app_module.convert_to_czk(1000.0, "CZK", "2026-01-10") == 1000.0


def test_convert_missing_currency_returns_none():
    assert app_module.convert_to_czk(1000.0, "", "2026-01-10") is None


def test_convert_none_castka_returns_none():
    assert app_module.convert_to_czk(None, "EUR", "2026-01-10") is None


def test_convert_unknown_rate_returns_none(monkeypatch):
    monkeypatch.setattr(app_module, "fetch_cnb_rate", lambda date_str: {})
    assert app_module.convert_to_czk(1000.0, "EUR", "2026-01-10") is None


def test_convert_uses_fetched_rate(monkeypatch):
    monkeypatch.setattr(app_module, "fetch_cnb_rate", lambda date_str: {"EUR": 25.0})
    assert app_module.convert_to_czk(100.0, "eur", "2026-01-10") == 2500.0


def test_fetch_cnb_rate_parses_pipe_delimited_response(monkeypatch):
    sample_response = (
        "10.03.2026 #48\n"
        "Country|Currency|Amount|Code|Rate\n"
        "Germany|euro|1|EUR|24,740\n"
        "USA|dollar|1|USD|22,910\n"
        "Japan|yen|100|JPY|15,230\n"
    )

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return sample_response.encode("utf-8")

    monkeypatch.setattr(app_module.urllib.request, "urlopen", lambda url, timeout=5: FakeResponse())

    rates = app_module.fetch_cnb_rate("2026-03-10")
    assert rates["EUR"] == 24.74
    assert rates["USD"] == 22.91
    assert rates["JPY"] == 0.1523


def test_fetch_cnb_rate_returns_empty_dict_on_network_failure(monkeypatch):
    def boom(url, timeout=5):
        raise OSError("network down")

    monkeypatch.setattr(app_module.urllib.request, "urlopen", boom)
    assert app_module.fetch_cnb_rate("2026-03-10") == {}


def test_save_invoice_populates_castka_czk_for_czk(client, stub_extraction):
    upload_resp = client.get("/api/invoices")  # sanity: authenticated
    assert upload_resp.status_code == 200

    resp = client.post(
        "/api/save",
        json={
            "invoice_id": "inv-fx-1",
            "fields": {
                "dodavatel": {"nazev": "Test", "ico": "1", "dic": ""},
                "castka": 1000.0,
                "mena": "CZK",
                "datum_vystaveni": "2026-01-10",
            },
        },
    )
    assert resp.status_code == 200
    invoices = client.get("/api/invoices").get_json()["invoices"]
    assert invoices[0]["castka_czk"] == 1000.0


def test_save_invoice_populates_castka_czk_for_eur_using_fake_rate(client, stub_extraction):
    client.post(
        "/api/save",
        json={
            "invoice_id": "inv-fx-2",
            "fields": {
                "dodavatel": {"nazev": "Test", "ico": "2", "dic": ""},
                "castka": 100.0,
                "mena": "EUR",
                "datum_vystaveni": "2026-01-10",
            },
        },
    )
    invoices = client.get("/api/invoices").get_json()["invoices"]
    assert invoices[0]["castka_czk"] == 2500.0  # FAKE_CNB_RATES["EUR"] == 25.0 in conftest

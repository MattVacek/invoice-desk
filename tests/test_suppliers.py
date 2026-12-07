import io
import os

FIXTURES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures")


def _save_invoice(client, invoice_id, dodavatel, castka=1000.0, mena="CZK"):
    fields = {
        "dodavatel": dodavatel,
        "odberatel": {"nazev": "Vzorová firma s.r.o.", "ico": "24601203", "dic": "CZ24601203"},
        "jazyk": "cs",
        "castka": castka,
        "mena": mena,
        "variabilni_symbol": "",
        "datum_vystaveni": "2026-01-10",
        "datum_splatnosti": "2026-01-24",
        "popis": "Testovaci faktura.",
    }
    return client.post(
        "/api/save",
        json={"invoice_id": invoice_id, "fields": fields, "raw_text": "..."},
    )


def test_two_invoices_same_ico_share_one_supplier(client):
    _save_invoice(client, "inv-1", {"nazev": "AutoDily Praha s.r.o.", "ico": "27182818", "dic": "CZ27182818"})
    _save_invoice(client, "inv-2", {"nazev": "AutoDily Praha, s.r.o.", "ico": "27182818", "dic": "CZ27182818"})

    suppliers = client.get("/api/suppliers").get_json()["suppliers"]
    assert len(suppliers) == 1
    assert suppliers[0]["invoice_count"] == 2


def test_supplier_totals_include_celkem_and_dph(client):
    _save_invoice(client, "inv-1", {"nazev": "AutoDily Praha s.r.o.", "ico": "27182818", "dic": "CZ27182818"}, castka=1000.0)
    _save_invoice(client, "inv-2", {"nazev": "AutoDily Praha, s.r.o.", "ico": "27182818", "dic": "CZ27182818"}, castka=500.0)

    suppliers = client.get("/api/suppliers").get_json()["suppliers"]
    assert len(suppliers) == 1
    assert suppliers[0]["celkem"] == 1500.0
    # _save_invoice doesn't pass castka_dph, so it's stored as NULL on both rows;
    # SUM() over all-NULL values must come back NULL (not crash), not 0.
    assert suppliers[0]["celkem_dph"] is None


def test_supplier_dph_sum_ignores_null_rows(client):
    res = client.post(
        "/api/save",
        json={
            "invoice_id": "inv-3",
            "fields": {
                "dodavatel": {"nazev": "Firma S DPH", "ico": "33333333", "dic": "CZ33333333"},
                "odberatel": {"nazev": "Vzorová firma s.r.o.", "ico": "24601203", "dic": "CZ24601203"},
                "jazyk": "cs",
                "castka": 1210.0,
                "castka_dph": 210.0,
                "mena": "CZK",
                "variabilni_symbol": "",
                "datum_vystaveni": "2026-01-10",
                "datum_splatnosti": "2026-01-24",
                "popis": "Testovaci faktura s DPH.",
            },
            "raw_text": "...",
        },
    )
    assert res.status_code == 200
    # A second invoice for the same supplier without castka_dph should not zero out the sum.
    _save_invoice(client, "inv-4", {"nazev": "Firma S DPH", "ico": "33333333", "dic": "CZ33333333"}, castka=500.0)

    suppliers = client.get("/api/suppliers").get_json()["suppliers"]
    supplier = next(s for s in suppliers if s["ico"] == "33333333")
    assert supplier["celkem"] == 1710.0
    assert supplier["celkem_dph"] == 210.0


def test_different_ico_creates_separate_suppliers(client):
    _save_invoice(client, "inv-1", {"nazev": "Firma A", "ico": "11111111", "dic": ""})
    _save_invoice(client, "inv-2", {"nazev": "Firma B", "ico": "22222222", "dic": ""})

    suppliers = client.get("/api/suppliers").get_json()["suppliers"]
    assert len(suppliers) == 2


def test_supplier_with_no_ico_falls_back_to_name(client):
    _save_invoice(client, "inv-1", {"nazev": "Bezicova Firma", "ico": "", "dic": ""})
    _save_invoice(client, "inv-2", {"nazev": "Bezicova Firma", "ico": "", "dic": ""})

    suppliers = client.get("/api/suppliers").get_json()["suppliers"]
    assert len(suppliers) == 1
    assert suppliers[0]["invoice_count"] == 2

def _save(client, invoice_id, **overrides):
    fields = {
        "dodavatel": {"nazev": "Muenchen Fahrzeughandel GmbH", "ico": "", "dic": "DE811222333"},
        "odberatel": {"nazev": "Vzorová firma s.r.o.", "ico": "24601203", "dic": "CZ24601203"},
        "jazyk": "en",
        "castka": 1000.0,
        "mena": "EUR",
        "variabilni_symbol": "",
        "datum_vystaveni": "2026-02-11",
        "datum_splatnosti": "2026-02-25",
        "castka_dph": 210.0,
        "datum_zdanitelneho_plneni": "2026-02-09",
        "popis": "Porsche 911 parts shipment.",
    }
    fields.update(overrides.pop("fields", {}))
    payload = {
        "invoice_id": invoice_id,
        "fields": fields,
        "raw_text": "SECRET-RAW-TEXT-MARKER",
    }
    payload.update(overrides)
    return client.post("/api/save", json=payload)


def test_filter_by_paid_status(client):
    _save(client, "inv-1")
    _save(client, "inv-2")
    client.post("/api/invoices/inv-1/paid", json={"zaplaceno": True})

    unpaid = client.get("/api/invoices?paid=false").get_json()["invoices"]
    paid = client.get("/api/invoices?paid=true").get_json()["invoices"]
    assert [i["id"] for i in unpaid] == ["inv-2"]
    assert [i["id"] for i in paid] == ["inv-1"]


def test_filter_by_currency(client):
    _save(client, "inv-1", fields={"mena": "EUR"})
    _save(client, "inv-2", fields={"mena": "CZK"})

    eur_only = client.get("/api/invoices?mena=EUR").get_json()["invoices"]
    assert [i["id"] for i in eur_only] == ["inv-1"]


def test_filter_by_date_range(client):
    _save(client, "inv-1", fields={"datum_vystaveni": "2026-01-05"})
    _save(client, "inv-2", fields={"datum_vystaveni": "2026-03-05"})

    in_range = client.get("/api/invoices?date_from=2026-02-01&date_to=2026-04-01").get_json()["invoices"]
    assert [i["id"] for i in in_range] == ["inv-2"]


def test_free_text_search_matches_popis(client):
    _save(client, "inv-1", fields={"popis": "Porsche 911 nárazník"})
    _save(client, "inv-2", fields={"popis": "Kancelářské potřeby"})

    results = client.get("/api/invoices?q=Porsche").get_json()["invoices"]
    assert [i["id"] for i in results] == ["inv-1"]


def test_csv_export_contains_header_and_row(client):
    _save(client, "inv-1")
    resp = client.get("/api/invoices/export.csv")
    assert resp.status_code == 200
    assert resp.mimetype == "text/csv"
    body = resp.get_data(as_text=True)
    assert "id" in body.splitlines()[0]
    assert "inv-1" in body


def test_csv_export_includes_new_fields_and_omits_raw_text(client):
    _save(client, "inv-1")
    resp = client.get("/api/invoices/export.csv")
    body = resp.get_data(as_text=True)
    header = body.splitlines()[0]
    assert "castka_dph" in header
    assert "datum_zdanitelneho_plneni" in header
    assert "raw_text" not in header
    assert "SECRET-RAW-TEXT-MARKER" not in body


def test_csv_export_respects_filters(client):
    _save(client, "inv-1", fields={"mena": "EUR"})
    _save(client, "inv-2", fields={"mena": "CZK"})
    resp = client.get("/api/invoices/export.csv?mena=EUR")
    body = resp.get_data(as_text=True)
    assert "inv-1" in body
    assert "inv-2" not in body


def test_dashboard_aggregates_by_month_czk_supplier_and_currency(client):
    _save(
        client,
        "inv-1",
        fields={"mena": "EUR", "castka": 100.0, "castka_dph": 21.0, "datum_vystaveni": "2026-02-11"},
    )
    _save(
        client,
        "inv-2",
        fields={"mena": "EUR", "castka": 50.0, "castka_dph": 10.5, "datum_vystaveni": "2026-02-20"},
    )

    data = client.get("/api/dashboard").get_json()
    assert "by_month" not in data

    month_czk = data["by_month_czk"][0]
    assert month_czk["month"] == "2026-02"
    assert month_czk["total_dph"] == 31.5

    assert len(data["by_supplier"]) == 1
    assert data["by_supplier"][0]["total"] == 150.0

    assert data["by_currency"][0]["mena"] == "EUR"
    assert data["by_currency"][0]["total"] == 150.0
    assert data["by_currency"][0]["invoice_count"] == 2


def test_dashboard_by_supplier_respects_date_range(client):
    _save(client, "inv-1", fields={"mena": "EUR", "castka": 100.0, "datum_vystaveni": "2026-01-05"})
    _save(client, "inv-2", fields={"mena": "EUR", "castka": 50.0, "datum_vystaveni": "2026-03-05"})

    data = client.get("/api/dashboard?date_from=2026-02-01&date_to=2026-04-01").get_json()
    assert len(data["by_supplier"]) == 1
    assert data["by_supplier"][0]["total"] == 50.0

    all_time = client.get("/api/dashboard").get_json()
    assert len(all_time["by_supplier"]) == 1
    assert all_time["by_supplier"][0]["total"] == 150.0

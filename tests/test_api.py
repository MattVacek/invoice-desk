import io
import os

FIXTURES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures")


def _upload_fixture(client, filename="sample_cz_parts_invoice.pdf"):
    path = os.path.join(FIXTURES_DIR, filename)
    with open(path, "rb") as f:
        data = f.read()
    return client.post(
        "/api/upload",
        data={"file": (io.BytesIO(data), filename)},
        content_type="multipart/form-data",
    )


def test_upload_rejects_missing_file(client):
    resp = client.post("/api/upload", data={}, content_type="multipart/form-data")
    assert resp.status_code == 400


def test_upload_rejects_disallowed_extension(client):
    resp = client.post(
        "/api/upload",
        data={"file": (io.BytesIO(b"not a real file"), "invoice.exe")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 400


def test_upload_save_and_list_roundtrip(client, stub_extraction):
    upload_resp = _upload_fixture(client)
    assert upload_resp.status_code == 200
    uploaded = upload_resp.get_json()
    assert uploaded["fields"]["dodavatel"]["nazev"] == stub_extraction["dodavatel"]["nazev"]

    save_resp = client.post(
        "/api/save",
        json={
            "invoice_id": uploaded["invoice_id"],
            "original_filename": uploaded["original_filename"],
            "stored_filename": uploaded["stored_filename"],
            "raw_text": uploaded["raw_text"],
            "extraction_method": uploaded["extraction_method"],
            "fields": uploaded["fields"],
        },
    )
    assert save_resp.status_code == 200

    list_resp = client.get("/api/invoices")
    assert list_resp.status_code == 200
    invoices = list_resp.get_json()["invoices"]
    assert len(invoices) == 1
    assert invoices[0]["id"] == uploaded["invoice_id"]
    assert invoices[0]["castka"] == stub_extraction["castka"]
    assert invoices[0]["castka_dph"] == stub_extraction["castka_dph"]
    assert invoices[0]["datum_zdanitelneho_plneni"] == stub_extraction["datum_zdanitelneho_plneni"]
    assert invoices[0]["extraction_status"] == stub_extraction["extraction_status"]
    assert invoices[0]["extraction_note"] == stub_extraction["extraction_note"]


def test_upload_surfaces_extraction_quality_fields(client, stub_extraction, monkeypatch):
    # /api/upload always goes through extract_via_vision now (never the direct-text
    # path), so that's the function this test needs to stub.
    fake_data = dict(stub_extraction)
    fake_data["extraction_status"] = "suspicious"
    fake_data["extraction_note"] = "Castka se neshoduje se souctem polozek."

    def fake_extract_via_vision(image_b64_list, media_type="image/png"):
        return dict(fake_data)

    import app as app_module

    monkeypatch.setattr(app_module, "extract_via_vision", fake_extract_via_vision)

    upload_resp = _upload_fixture(client)
    assert upload_resp.status_code == 200
    fields = upload_resp.get_json()["fields"]
    assert fields["extraction_status"] == "suspicious"
    assert fields["extraction_note"] == "Castka se neshoduje se souctem polozek."


def test_upload_overrides_ok_status_when_zaklad_is_negative(client, stub_extraction, monkeypatch):
    # Real case pulled from the live Pi demo: a prepaid accounting invoice
    # ("Jake&James Accounting s.r.o.") where the invoice total ("CELKEM K UHRADE")
    # is 0 because it was already paid via zalohy, but DPH is still 693 - the model
    # transcribes both numbers correctly and still calls it "ok", but the derived
    # Zaklad (castka - castka_dph) is negative. The deterministic backstop in
    # /api/upload must override that to "suspicious" regardless of what the model said.
    fake_data = dict(stub_extraction)
    fake_data["castka"] = 0.0
    fake_data["castka_dph"] = 693.0
    fake_data["extraction_status"] = "ok"
    fake_data["extraction_note"] = ""

    import app as app_module

    monkeypatch.setattr(app_module, "extract_via_vision", lambda *a, **k: dict(fake_data))

    upload_resp = _upload_fixture(client)
    assert upload_resp.status_code == 200
    fields = upload_resp.get_json()["fields"]
    assert fields["castka"] == 0.0
    assert fields["castka_dph"] == 693.0
    assert fields["extraction_status"] == "suspicious"
    assert "základ" in fields["extraction_note"].lower()


def test_document_route_serves_uploaded_file_and_404s_for_missing(client, stub_extraction):
    upload_resp = _upload_fixture(client)
    uploaded = upload_resp.get_json()
    client.post(
        "/api/save",
        json={
            "invoice_id": uploaded["invoice_id"],
            "original_filename": uploaded["original_filename"],
            "stored_filename": uploaded["stored_filename"],
            "raw_text": uploaded["raw_text"],
            "extraction_method": uploaded["extraction_method"],
            "fields": uploaded["fields"],
        },
    )

    resp = client.get(f"/api/invoices/{uploaded['invoice_id']}/document")
    assert resp.status_code == 200

    missing_resp = client.get("/api/invoices/does-not-exist/document")
    assert missing_resp.status_code == 404


def test_document_route_requires_auth(raw_client):
    resp = raw_client.get("/api/invoices/some-id/document")
    assert resp.status_code == 401


def test_mark_paid_toggle(client, stub_extraction):
    upload_resp = _upload_fixture(client)
    uploaded = upload_resp.get_json()
    client.post(
        "/api/save",
        json={
            "invoice_id": uploaded["invoice_id"],
            "fields": uploaded["fields"],
            "raw_text": uploaded["raw_text"],
        },
    )

    resp = client.post(f"/api/invoices/{uploaded['invoice_id']}/paid", json={"zaplaceno": True})
    assert resp.status_code == 200

    invoices = client.get("/api/invoices").get_json()["invoices"]
    assert invoices[0]["zaplaceno"] == 1


def test_delete_single_invoice(client, stub_extraction):
    upload_resp = _upload_fixture(client)
    uploaded = upload_resp.get_json()
    client.post("/api/save", json={"invoice_id": uploaded["invoice_id"], "fields": uploaded["fields"]})

    assert len(client.get("/api/invoices").get_json()["invoices"]) == 1

    resp = client.delete(f"/api/invoices/{uploaded['invoice_id']}")
    assert resp.status_code == 200
    assert client.get("/api/invoices").get_json()["invoices"] == []

    missing_resp = client.delete(f"/api/invoices/{uploaded['invoice_id']}")
    assert missing_resp.status_code == 404


def test_delete_all_clears_invoices(client, stub_extraction):
    upload_resp = _upload_fixture(client)
    uploaded = upload_resp.get_json()
    client.post("/api/save", json={"invoice_id": uploaded["invoice_id"], "fields": uploaded["fields"]})

    assert len(client.get("/api/invoices").get_json()["invoices"]) == 1

    assert len(client.get("/api/suppliers").get_json()["suppliers"]) == 1

    resp = client.post("/api/invoices/delete_all")
    assert resp.status_code == 200
    assert client.get("/api/invoices").get_json()["invoices"] == []
    assert client.get("/api/suppliers").get_json()["suppliers"] == []

"""Generates synthetic invoice PDFs into fixtures/ for use in tests.

These are NOT real customer invoices — placeholders until real (or
representative) samples are available from the customer (see timeline.md).
They exist so the direct-text-extraction path (PyPDF) can be exercised in
tests without hitting the Claude API and without real invoice data.

Run manually when a fixture needs to be regenerated:
    venv/Scripts/python.exe fixtures/generate_fixtures.py
"""

import os

import pymupdf as fitz  # PyMuPDF

FIXTURES_DIR = os.path.dirname(os.path.abspath(__file__))


def make_pdf(filename, lines):
    doc = fitz.open()
    page = doc.new_page()
    y = 72
    for line in lines:
        page.insert_text((72, y), line, fontsize=11)
        y += 16
    doc.save(os.path.join(FIXTURES_DIR, filename))
    doc.close()


CZ_PARTS_INVOICE = [
    "FAKTURA - DANOVY DOKLAD",
    "Cislo faktury: 2026-0142",
    "",
    "Dodavatel: AutoDily Praha s.r.o.",
    "ICO: 27182818    DIC: CZ27182818",
    "",
    "Odberatel: Vzorová firma s.r.o.",
    "ICO: 24601203    DIC: CZ24601203",
    "",
    "Datum vystaveni: 2026-03-04",
    "Datum splatnosti: 2026-03-18",
    "Variabilni symbol: 20260142",
    "",
    "Polozka: Predni narazník Porsche 911 (991), original",
    "Mnozstvi: 1 ks",
    "Cena celkem: 48500.00 CZK",
    "",
    "Celkem k uhrade: 48500.00 CZK",
]

EN_CUSTOMS_INVOICE = [
    "COMMERCIAL INVOICE / CUSTOMS DECLARATION",
    "Invoice No: DE-2026-8831",
    "",
    "Supplier: Muenchen Fahrzeughandel GmbH",
    "VAT ID: DE811222333",
    "",
    "Customer: Vzorová firma s.r.o.",
    "Tax ID: CZ24601203",
    "",
    "Issue date: 2026-02-11",
    "Due date: 2026-02-25",
    "",
    "Item: Import duty and freight forwarding, chassis WP0ZZZ99ZTS392124",
    "Vehicle: Porsche 911 Turbo S, 2023",
    "Freight (DE -> CZ): 1200.00 EUR",
    "Import duty (10%): 3400.00 EUR",
    "Import VAT (21%): 8200.00 EUR",
    "",
    "Total due: 12800.00 EUR",
]


if __name__ == "__main__":
    make_pdf("sample_cz_parts_invoice.pdf", CZ_PARTS_INVOICE)
    make_pdf("sample_en_customs_invoice.pdf", EN_CUSTOMS_INVOICE)
    print("Generated fixtures in", FIXTURES_DIR)

import os

import app as app_module

FIXTURES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures")


def test_direct_text_extraction_reads_synthetic_cz_invoice():
    path = os.path.join(FIXTURES_DIR, "sample_cz_parts_invoice.pdf")
    text = app_module.try_direct_text_extraction(path)
    assert text is not None
    assert "AutoDily" in text
    assert "48500" in text


def test_direct_text_extraction_reads_synthetic_en_invoice():
    path = os.path.join(FIXTURES_DIR, "sample_en_customs_invoice.pdf")
    text = app_module.try_direct_text_extraction(path)
    assert text is not None
    assert "Muenchen Fahrzeughandel" in text
    assert "WP0ZZZ99ZTS392124" in text


def test_direct_text_extraction_returns_none_for_non_pdf():
    assert app_module.try_direct_text_extraction("some_file.png") is None


def test_sanity_check_flags_negative_zaklad():
    # Real case from the live demo: a prepaid accounting invoice where the model
    # correctly read castka=0 ("CELKEM K UHRADE", already paid via zalohy) and
    # castka_dph=693 (the VAT on the original 3300+693=3993 total) - individually
    # correct numbers that make the derived Zaklad (castka - castka_dph) negative.
    status, note = app_module.sanity_check_fields(0.0, 693.0, "ok", "")
    assert status == "suspicious"
    assert "zaklad" in note.lower() or "základ" in note.lower()


def test_sanity_check_passes_through_normal_invoice():
    status, note = app_module.sanity_check_fields(3993.0, 693.0, "ok", "")
    assert status == "ok"
    assert note == ""


def test_sanity_check_preserves_existing_suspicious_note():
    status, note = app_module.sanity_check_fields(0.0, 693.0, "suspicious", "Jiny duvod.")
    assert status == "suspicious"
    assert note.startswith("Jiny duvod.")

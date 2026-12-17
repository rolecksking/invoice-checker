from datetime import date
from decimal import Decimal

import pytest

from invoice_checker.grounding import contains_text, currency_limit, dates_in, ground, numbers_in
from invoice_checker.pdf import MAX_BYTES, PdfError, read_pdf
from invoice_checker.samples import load_samples
from invoice_checker.schema import iter_fields

from .builders import f, invoice

SAMPLES = load_samples()


@pytest.mark.parametrize("key", SAMPLES)
def test_every_correct_sample_value_is_found_in_its_pdf(key):
    sample = SAMPLES[key]
    inv, con, _ = sample.saved()
    for which, model in (("invoice", inv), ("contract", con)):
        grounded = ground(model, read_pdf(sample.pdf(which)))
        low = [name for name, field in iter_fields(grounded) if field.confidence < 0.8]
        assert low == []


def test_invented_values_lose_confidence():
    text = "Northwind Ltd INV-1001 12 March 2026 total 621.50"
    inv = ground(invoice(total=9999.0, vendor="Someone Else"), text)
    assert inv.total.confidence == 0.3 and inv.vendor.confidence == 0.3
    assert inv.invoice_number.confidence == 0.95 and inv.invoice_date.confidence == 0.95


def test_grounding_never_raises_confidence():
    assert ground(invoice(total=f(621.5, 0.4)), "621.50").total.confidence == 0.4


def test_numbers():
    found = numbers_in("USD1,234.50 and $5, 10% of 0.015. Ref 12.34.56")
    assert {Decimal("1234.5"), Decimal(5), Decimal(10), Decimal("0.015")} <= found
    assert Decimal(234) not in found


def test_dates():
    clear, unclear = dates_in("2026-03-12, 3rd April 2026, May 5, 2026, 25/12/2026, 03/04/2027")
    assert clear == {date(2026, 3, 12), date(2026, 4, 3), date(2026, 5, 5), date(2026, 12, 25)}
    assert unclear == {date(2027, 3, 4), date(2027, 4, 3)}


@pytest.mark.parametrize("value,text,limit", [
    ("USD", "Total USD 5", 1.0), ("USD", "USD5.00", 1.0), ("EUR", "Total €5", 1.0), ("CAD", "C$5", 1.0), ("CZK", "Total 5 CZK", 1.0),
    ("USD", "Total $5", 0.5),  # whose dollars?
    ("USD", "Total USD 5 (EUR 4)", 0.5),  # two currencies
    ("USD", "Total €5", 0.3), ("CAD", "US$5", 0.3), ("USD", "Total 5", 0.3), ("CAD", "cadence, CADET", 0.3),
])
def test_currency_must_be_shown_in_the_document(value, text, limit):
    assert currency_limit(value, text) == limit


def test_text_matches_whole_words_only():
    assert contains_text("INV-100", "Number: INV-100") and not contains_text("INV-100", "Number: INV-1001")


@pytest.mark.parametrize("data,message", [(b"hello", "isn't a PDF"), (b"%PDF-1.7 broken", "couldn't be read"), (b"%PDF-" + b"0" * MAX_BYTES, "larger than")])
def test_bad_files_get_clear_errors(data, message):
    with pytest.raises(PdfError, match=message):
        read_pdf(data)

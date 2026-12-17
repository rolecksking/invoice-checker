import pytest
from pydantic import ValidationError

from invoice_checker.schema import Invoice
from invoice_checker.validation import APPROVED, NEEDS_REVIEW, terms_key, validate

from .builders import contract, f, invoice


def failed(result):
    return {c.id for c in result.checks if not c.passed}


def test_clean_invoice_is_approved():
    result = validate(invoice(), contract())
    assert result.status == APPROVED and result.reasons == []


def test_wrong_line_amount():
    inv = invoice([("Desk chair", 4.0, 85.0, 360.0)], subtotal=360.0, tax=0.0, total=360.0)
    result = validate(inv, contract())
    assert result.status == NEEDS_REVIEW and failed(result) == {"line_math"}
    assert "4 × 85.00 = 340.00, but the invoice says 360.00" in result.reasons[0]


def test_decimal_math_has_no_float_errors():
    inv = invoice([("Bolt", 3.0, 0.1, 0.3), ("Nut", 3.0, 0.7, 2.1)], subtotal=2.4, tax=0.0, total=2.4)
    assert validate(inv, contract([("Bolt", 0.1), ("Nut", 0.7)])).status == APPROVED


@pytest.mark.parametrize("amount,ok", [(33.33, True), (33.34, True), (33.35, False)])
def test_line_math_allows_one_cent_of_rounding(amount, ok):
    inv = invoice([("Hour", 1.5, 22.22, amount)], subtotal=amount, tax=0.0, total=amount)
    assert ("line_math" not in failed(validate(inv, contract([("Hour", 22.22)])))) is ok


@pytest.mark.parametrize("changes", [{"subtotal": 560.0, "total": 616.5}, {"total": 700.0}])
def test_wrong_subtotal_or_total(changes):
    assert failed(validate(invoice(**changes), contract())) == {"totals"}


@pytest.mark.parametrize("rate,word", [(80.0, "above"), (90.0, "below")])
def test_price_differs_from_contract_rate(rate, word):
    result = validate(invoice(), contract([("Desk chair", rate), ("Desk lamp", 22.5)]))
    assert failed(result) == {"contract_rates"} and word in result.reasons[0]


def test_rate_difference_under_a_cent_is_still_a_difference():
    inv = invoice([("API call", 10000.0, 0.015, 150.0)], subtotal=150.0, tax=0.0, total=150.0)
    result = validate(inv, contract([("API call", 0.01)]))
    assert failed(result) == {"contract_rates"} and "0.015" in result.reasons[0]


def test_item_not_in_contract():
    assert failed(validate(invoice(), contract([("Desk chair", 85.0)]))) == {"contract_rates"}


def test_contract_with_two_rates_for_one_item():
    rates = [("Desk chair", 85.0), ("desk chair", 99.0), ("Desk lamp", 22.5)]
    assert failed(validate(invoice(), contract(rates))) == {"contract_rates"}


@pytest.mark.parametrize("name,ok", [("NORTHWIND LTD.", True), ("Northwind Inc", False), ("Northwood Ltd", False)])
def test_vendor_match(name, ok):
    assert ("vendor" not in failed(validate(invoice(), contract(vendor=name)))) is ok


@pytest.mark.parametrize("day,ok", [("2026-01-01", True), ("2026-12-31", True), ("2025-12-31", False), ("2027-01-01", False)])
def test_invoice_date_limits_are_inclusive(day, ok):
    assert ("contract_dates" not in failed(validate(invoice(invoice_date=day), contract()))) is ok


@pytest.mark.parametrize("day", ["2026-02-30", "12/03/2026"])
def test_unreadable_date_fails(day):
    assert "contract_dates" in failed(validate(invoice(invoice_date=day), contract()))


def test_currency_mismatch_needs_review_even_if_numbers_match():
    result = validate(invoice(currency="EUR"), contract(currency="USD"))
    assert result.status == NEEDS_REVIEW and failed(result) == {"currency"}
    assert "invoice is in EUR, but the contract is in USD" in result.reasons[0]


def test_currency_ignores_case():
    assert validate(invoice(currency="usd"), contract()).status == APPROVED


def test_payment_terms_mismatch_needs_review():
    result = validate(invoice(payment_terms="Net 15"), contract(payment_terms="Net 30"))
    assert result.status == NEEDS_REVIEW and failed(result) == {"payment_terms"}
    assert "“Net 15”, but the contract says “Net 30”" in result.reasons[0]


@pytest.mark.parametrize("terms", ["NET 30", "Net 30 days", "30 days", "30 days net", "Due within 30 days", "Payment is due within 30 days of the invoice date."])
def test_same_payment_terms_in_other_words(terms):
    assert validate(invoice(payment_terms=terms), contract(payment_terms="Net 30")).status == APPROVED


@pytest.mark.parametrize("terms", ["Net 3", "Net 300", "2/10 Net 30", "30 days end of month", "Within 30 days of receipt", "Due on receipt", "Net 30 or Net 60"])
def test_payment_terms_that_are_not_net_30(terms):
    assert terms_key(terms) != "net 30"
    assert failed(validate(invoice(payment_terms=terms), contract(payment_terms="Net 30"))) == {"payment_terms"}


def test_duplicate():
    result = validate(invoice(), contract(), seen_on="2026-03-01")
    assert failed(result) == {"duplicate"} and "2026-03-01" in result.reasons[0]


def test_low_confidence_alone_needs_review():
    result = validate(invoice(total=f(621.5, 0.79)), contract())
    assert result.status == NEEDS_REVIEW and failed(result) == {"confidence"}
    assert "Invoice total has low confidence (79%)" in result.reasons[0]


def test_confidence_at_threshold_passes():
    assert validate(invoice(total=f(621.5, 0.8)), contract()).status == APPROVED


@pytest.mark.parametrize("field,check", [("total", "totals"), ("vendor", "vendor"), ("currency", "currency"), ("payment_terms", "payment_terms"), ("invoice_number", "duplicate"), ("invoice_date", "contract_dates")])
def test_missing_data_never_passes(field, check):
    assert {check, "confidence"} <= failed(validate(invoice(**{field: f(None, 0.0)}), contract()))


def test_missing_due_date_is_allowed():
    assert validate(invoice(due_date=f(None, 0.0)), contract()).status == APPROVED


def test_invoice_without_lines_fails():
    inv = invoice().model_copy(update={"line_items": []})
    assert {"line_math", "totals", "contract_rates"} <= failed(validate(inv, contract()))


@pytest.mark.parametrize("change", [{"extra": 1}, {"total": f("621.50")}, {"total": f(1.0, 1.5)}, {"total": f(float("nan"))}])
def test_schema_is_strict(change):
    with pytest.raises(ValidationError):
        Invoice.model_validate(invoice().model_dump() | change)

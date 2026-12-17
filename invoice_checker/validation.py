"""Every decision about an invoice is made here, in plain code. The LLM has no say.

Rule of thumb: a check that can't be completed (missing data) fails. It never passes silently.
"""

import re
import unicodedata
from dataclasses import asdict, dataclass
from decimal import Decimal

from .schema import Contract, Invoice, NumberField, iter_fields

CONFIDENCE_THRESHOLD = 0.8
CENT = Decimal("0.01")
OPTIONAL_FIELDS = {"due date"}  # many valid invoices give payment terms instead

APPROVED = "Approved"
NEEDS_REVIEW = "Needs review"

CHECK_LABELS = {
    "line_math": "Line math adds up",
    "totals": "Totals match",
    "contract_rates": "Unit prices match contract rates",
    "vendor": "Vendor matches",
    "currency": "Currency matches the contract",
    "payment_terms": "Payment terms match the contract",
    "contract_dates": "Invoice date is inside contract dates",
    "duplicate": "Invoice number not seen before",
    "confidence": "All fields read with confidence",
}


@dataclass(frozen=True)
class Check:
    id: str
    passed: bool
    reason: str

    @property
    def label(self) -> str:
        return CHECK_LABELS[self.id]


@dataclass(frozen=True)
class Result:
    status: str
    checks: list[Check]

    @property
    def reasons(self) -> list[str]:
        return [c.reason for c in self.checks if not c.passed]

    def to_dict(self) -> dict:
        return {"status": self.status, "checks": [asdict(c) for c in self.checks]}


def money(field: NumberField) -> Decimal | None:
    """Exact decimal, so 0.1 + 0.2 style float errors can't fail (or pass) a check."""
    return None if field.value is None else Decimal(str(field.value))


def fmt(amount: Decimal) -> str:
    return f"{amount:,.2f}" if amount == amount.quantize(CENT) else f"{amount:,f}"


def normalise(text: str | None) -> str:
    """Lower case, no accents or punctuation, single spaces."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[^\w\s]|_", " ", text.replace("&", " and ")).split())


_SUFFIXES = {"limited": "ltd", "incorporated": "inc", "corporation": "corp", "company": "co"}


def vendor_key(name: str | None) -> str:
    """'Acme Limited' = 'ACME Ltd.', but 'Acme Ltd' and 'Acme Inc' stay different companies."""
    return " ".join(_SUFFIXES.get(w, w) for w in normalise(name).split())


def number_key(number: str | None) -> str:
    """'INV-001', 'inv 001' and 'INV001' are the same invoice number."""
    return normalise(number).replace(" ", "")


def _check(check_id: str, problems: list[str], ok: str) -> Check:
    return Check(check_id, not problems, " ".join(problems) if problems else ok)


def check_line_math(inv: Invoice) -> Check:
    problems = [] if inv.line_items else ["No line items were found on the invoice."]
    for i, line in enumerate(inv.line_items, 1):
        qty, price, amount = money(line.quantity), money(line.unit_price), money(line.amount)
        if qty is None or price is None or amount is None:
            problems.append(f"Line {i}: quantity, unit price or amount is missing.")
        elif abs(qty * price - amount) > CENT:
            problems.append(f"Line {i}: {qty.normalize():f} × {fmt(price)} = {fmt((qty * price).quantize(CENT))}, but the invoice says {fmt(amount)}.")
    return _check("line_math", problems, "Quantity × unit price equals the amount on every line.")


def check_totals(inv: Invoice) -> Check:
    problems = []
    amounts = [money(line.amount) for line in inv.line_items]
    subtotal, tax, total = money(inv.subtotal), money(inv.tax), money(inv.total)
    if not amounts or None in amounts or subtotal is None:
        problems.append("The subtotal can't be checked because an amount is missing.")
    elif abs(sum(amounts) - subtotal) > CENT:
        problems.append(f"Lines add up to {fmt(sum(amounts))}, but the subtotal says {fmt(subtotal)}.")
    if subtotal is None or tax is None or total is None:
        problems.append("The total can't be checked because the subtotal, tax or total is missing.")
    elif abs(subtotal + tax - total) > CENT:
        problems.append(f"Subtotal + tax = {fmt(subtotal + tax)}, but the total says {fmt(total)}.")
    return _check("totals", problems, "Lines add up to the subtotal, and subtotal + tax equals the total.")


def check_contract_rates(inv: Invoice, contract: Contract) -> Check:
    problems = [] if inv.line_items else ["There are no invoice lines to compare with the contract."]
    rates: dict[str, set[Decimal | None]] = {}
    for rate in contract.rates:
        rates.setdefault(normalise(rate.description.value), set()).add(money(rate.unit_price))
    for i, line in enumerate(inv.line_items, 1):
        key, price = normalise(line.description.value), money(line.unit_price)
        name = f"Line {i} ({line.description.value or 'no description'})"
        agreed = rates.get(key, set()) if key else set()
        if not agreed:
            problems.append(f"{name}: no agreed rate in the contract.")
        elif len(agreed) > 1:
            problems.append(f"{name}: the contract lists more than one rate.")
        elif price is None or None in agreed:
            problems.append(f"{name}: the unit price or agreed rate is missing.")
        else:
            rate = next(iter(agreed))
            if price != rate:
                word = "above" if price > rate else "below"
                problems.append(f"{name}: {fmt(price)} is {fmt(abs(price - rate))} {word} the agreed rate of {fmt(rate)}.")
    return _check("contract_rates", problems, "Every unit price equals the agreed rate.")


def check_vendor(inv: Invoice, contract: Contract) -> Check:
    a, b = inv.vendor.value, contract.vendor.value
    if not vendor_key(a) or not vendor_key(b):
        return Check("vendor", False, "The vendor name is missing from the invoice or the contract.")
    if vendor_key(a) != vendor_key(b):
        return Check("vendor", False, f"The invoice is from “{a}”, but the contract is with “{b}”.")
    return Check("vendor", True, f"Both documents name {a}.")


def check_currency(inv: Invoice, contract: Contract) -> Check:
    a, b = ((m.currency.value or "").strip().upper() for m in (inv, contract))
    if not a or not b:
        return Check("currency", False, "The currency is missing from the invoice or the contract.")
    if a != b:
        return Check("currency", False, f"The invoice is in {a}, but the contract is in {b}.")
    return Check("currency", True, f"Both documents use {a}.")


_PLAIN_DAYS = re.compile(
    r"(?:net (\d+)(?: days)?"
    r"|(?:(?:payment|payable|due|is) )*(?:(?:within|in) )?(\d+) days(?: net)?(?: (?:from|of|after) (?:the )?(?:invoice date|date of (?:the )?invoice))?)"
)


def terms_key(terms: str | None) -> str:
    """'Net 30', '30 days' and 'due within 30 days of invoice date' are the same.

    Anything with more to it ('2/10 net 30', '30 days end of month') only matches the same words.
    """
    text = normalise(terms)
    days = _PLAIN_DAYS.fullmatch(text)
    return f"net {int(days[1] or days[2])}" if days else text


def check_payment_terms(inv: Invoice, contract: Contract) -> Check:
    a, b = inv.payment_terms.value, contract.payment_terms.value
    if not terms_key(a) or not terms_key(b):
        return Check("payment_terms", False, "The payment terms are missing from the invoice or the contract.")
    if terms_key(a) != terms_key(b):
        return Check("payment_terms", False, f"The invoice says “{a}”, but the contract says “{b}”.")
    return Check("payment_terms", True, f"Both documents say {a}." if a == b else f"“{a}” and “{b}” mean the same.")


def check_contract_dates(inv: Invoice, contract: Contract) -> Check:
    day, start, end = inv.invoice_date.as_date(), contract.valid_from.as_date(), contract.valid_to.as_date()
    if not (day and start and end):
        return Check("contract_dates", False, "The invoice date or a contract date is missing or unreadable.")
    if start > end:
        return Check("contract_dates", False, f"The contract dates are the wrong way round ({start} to {end}).")
    if not start <= day <= end:
        return Check("contract_dates", False, f"The invoice date {day} is outside the contract dates ({start} to {end}).")
    return Check("contract_dates", True, f"{day} is between {start} and {end}.")


def check_duplicate(inv: Invoice, seen_on: str | None) -> Check:
    number = inv.invoice_number.value
    if not number_key(number):
        return Check("duplicate", False, "There is no invoice number, so duplicates can't be ruled out.")
    if seen_on:
        return Check("duplicate", False, f"Invoice {number} from this vendor was already recorded on {seen_on}.")
    return Check("duplicate", True, f"Invoice {number} is new for this vendor.")


def check_confidence(inv: Invoice, contract: Contract) -> Check:
    problems = []
    for doc, model in (("Invoice", inv), ("Contract", contract)):
        for name, field in iter_fields(model):
            if field.value is None:
                if name not in OPTIONAL_FIELDS:
                    problems.append(f"{doc} {name} is missing.")
            elif field.confidence < CONFIDENCE_THRESHOLD:
                problems.append(f"{doc} {name} has low confidence ({field.confidence:.0%}).")
    return _check("confidence", problems, f"Every field is at or above {CONFIDENCE_THRESHOLD:.0%}.")


def validate(inv: Invoice, contract: Contract, seen_on: str | None = None) -> Result:
    """seen_on: the date this vendor + invoice number was recorded before, if it was."""
    checks = [
        check_line_math(inv),
        check_totals(inv),
        check_contract_rates(inv, contract),
        check_vendor(inv, contract),
        check_currency(inv, contract),
        check_payment_terms(inv, contract),
        check_contract_dates(inv, contract),
        check_duplicate(inv, seen_on),
        check_confidence(inv, contract),
    ]
    return Result(APPROVED if all(c.passed for c in checks) else NEEDS_REVIEW, checks)

from invoice_checker.schema import Contract, Invoice


def f(value, confidence=0.95):
    return {"value": value, "confidence": confidence}


def invoice(lines=None, **changes) -> Invoice:
    lines = lines or [("Desk chair", 4.0, 85.0, 340.0), ("Desk lamp", 10.0, 22.5, 225.0)]
    data = {
        "vendor": "Northwind Ltd", "invoice_number": "INV-1001", "invoice_date": "2026-03-12", "due_date": "2026-04-11", "currency": "USD",
        "subtotal": 565.0, "tax": 56.5, "total": 621.5, "payment_terms": "Net 30",
    } | changes
    fields = {k: v if isinstance(v, dict) else f(v) for k, v in data.items()}
    keys = ("description", "quantity", "unit_price", "amount")
    return Invoice.model_validate(fields | {"line_items": [dict(zip(keys, map(f, line))) for line in lines]})


def contract(rates=None, **changes) -> Contract:
    rates = rates or [("Desk chair", 85.0), ("Desk lamp", 22.5)]
    data = {"vendor": "Northwind Limited", "currency": "USD", "payment_terms": "Net 30", "valid_from": "2026-01-01", "valid_to": "2026-12-31"} | changes
    fields = {k: v if isinstance(v, dict) else f(v) for k, v in data.items()}
    return Contract.model_validate(fields | {"rates": [{"description": f(d), "unit_price": f(p)} for d, p in rates]})

"""Creates the sample PDF pairs, and expected.json with the correct answers.

Run: python -m scripts.make_samples
The numbers, names and companies are invented.
"""

import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(__file__).parent.parent / "samples"
STYLES = getSampleStyleSheet()

# Each line: description, quantity, unit price, amount as printed on the invoice.
SAMPLES = {
    "clean": {
        "title": "Clean invoice",
        "about": "Everything matches the contract.",
        "failing": [],
        "vendor": ("Brightway Office Supplies Ltd", "Brightway Office Supplies Limited"),
        "number": "BOS-2041", "date": ("2026-03-12", "12 March 2026"), "due": ("2026-04-11", "11 April 2026"),
        "lines": [("Ergonomic desk chair", 8, 145.00, 1160.00), ("LED desk lamp", 12, 32.50, 390.00), ("A4 paper (box)", 20, 18.75, 375.00)],
        "subtotal": 1925.00, "tax": 144.38, "total": 2069.38, "terms": ("Net 30", "30 days"), "currency": ("USD", "USD"),
        "rates": [("Ergonomic desk chair", 145.00), ("LED desk lamp", 32.50), ("A4 paper (box)", 18.75), ("Filing cabinet", 210.00)],
        "valid": (("2026-01-01", "1 January 2026"), ("2026-12-31", "31 December 2026")),
    },
    "math_error": {
        "title": "Math error",
        "about": "One line amount is wrong, and the mistake carries into the total.",
        "failing": ["line_math"],
        "vendor": ("Cedar Cleaning Services Ltd", "Cedar Cleaning Services Ltd"),
        "number": "CCS-0187", "date": ("2026-04-30", "April 30, 2026"), "due": ("2026-05-14", "May 14, 2026"),
        "lines": [("Daily office cleaning", 22, 65.00, 1430.00), ("Window cleaning", 2, 180.00, 460.00)],
        "subtotal": 1890.00, "tax": 189.00, "total": 2079.00, "terms": ("Net 14", "Net 14"), "currency": ("USD", "USD"),
        "rates": [("Daily office cleaning", 65.00), ("Window cleaning", 180.00)],
        "valid": (("2025-07-01", "July 1, 2025"), ("2026-06-30", "June 30, 2026")),
    },
    "rate_above_contract": {
        "title": "Price above contract",
        "about": "The math is right, but one price is higher than agreed.",
        "failing": ["contract_rates"],
        "vendor": ("Kestrel IT Consulting Inc", "Kestrel IT Consulting Inc."),
        "number": "KIT-5520", "date": ("2026-05-18", "2026-05-18"), "due": ("2026-07-02", "2026-07-02"),
        "lines": [("Senior engineer (hour)", 40, 135.00, 5400.00), ("Project manager (hour)", 12, 95.00, 1140.00)],
        "subtotal": 6540.00, "tax": 523.20, "total": 7063.20, "terms": ("Net 45", "Net 45"), "currency": ("USD", "USD"),
        "rates": [("Senior engineer (hour)", 120.00), ("Project manager (hour)", 95.00), ("Support analyst (hour)", 60.00)],
        "valid": (("2026-02-01", "2026-02-01"), ("2027-01-31", "2027-01-31")),
    },
    "duplicate": {
        "title": "Duplicate invoice",
        "about": "Everything matches, but this invoice number was already recorded.",
        "failing": ["duplicate"],
        "vendor": ("Harbour Freight Logistics Ltd", "Harbour Freight Logistics Ltd"),
        "number": "HFL-3302", "date": ("2026-02-20", "20 February 2026"), "due": ("2026-03-22", "22 March 2026"),
        "lines": [("Pallet delivery", 15, 48.00, 720.00), ("Warehouse storage (week)", 4, 110.00, 440.00)],
        "subtotal": 1160.00, "tax": 87.00, "total": 1247.00, "terms": ("Net 30", "Net 30"), "currency": ("GBP", "GBP"), "symbol": "£",
        "rates": [("Pallet delivery", 48.00), ("Warehouse storage (week)", 110.00)],
        "valid": (("2025-10-01", "1 October 2025"), ("2026-09-30", "30 September 2026")),
    },
    "currency_mismatch": {
        "title": "Wrong currency",
        "about": "The numbers match, but the invoice is in euros and the contract is in dollars.",
        "failing": ["currency"],
        "vendor": ("Alder Print Studio Ltd", "Alder Print Studio Ltd"),
        "number": "APS-0914", "date": ("2026-06-09", "9 June 2026"), "due": ("2026-07-09", "9 July 2026"),
        "lines": [("Brochure printing (pack)", 25, 42.00, 1050.00), ("Banner design", 3, 160.00, 480.00)],
        "subtotal": 1530.00, "tax": 153.00, "total": 1683.00, "terms": ("Net 30", "Net 30"), "currency": ("EUR", "USD"), "symbol": "€",
        "rates": [("Brochure printing (pack)", 42.00), ("Banner design", 160.00)],
        "valid": (("2026-01-15", "15 January 2026"), ("2027-01-14", "14 January 2027")),
    },
    "terms_mismatch": {
        "title": "Different payment terms",
        "about": "The invoice asks for payment in 15 days. The contract allows 30.",
        "failing": ["payment_terms"],
        "vendor": ("Juniper Security Systems Inc", "Juniper Security Systems Inc"),
        "number": "JSS-7718", "date": ("2026-08-03", "August 3, 2026"), "due": ("2026-08-18", "August 18, 2026"),
        "lines": [("Alarm monitoring (month)", 6, 75.00, 450.00), ("Camera installation", 4, 220.00, 880.00)],
        "subtotal": 1330.00, "tax": 106.40, "total": 1436.40, "terms": ("Net 15", "Net 30"), "currency": ("USD", "USD"),
        "rates": [("Alarm monitoring (month)", 75.00), ("Camera installation", 220.00)],
        "valid": (("2026-03-01", "March 1, 2026"), ("2027-02-28", "February 28, 2027")),
    },
}


def table(rows, widths):
    t = Table(rows, colWidths=widths, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EDF3")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#C5CED8")),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
    ]))
    return t


def save(path, title, blocks):
    doc = SimpleDocTemplate(str(path), pagesize=A4, title=title, author="Sample data", invariant=1)
    story = [Paragraph(title, STYLES["Title"])]
    for block in blocks:
        story += [Paragraph(block, STYLES["BodyText"]) if isinstance(block, str) else block, Spacer(1, 8)]
    doc.build(story)


def build(key, s):
    sign = s.get("symbol", "")
    folder = OUT / key
    folder.mkdir(parents=True, exist_ok=True)
    save(folder / "invoice.pdf", "INVOICE", [
        f"<b>{s['vendor'][0]}</b>", "Bill to: Meridian Finance Group",
        f"Invoice number: {s['number']}<br/>Invoice date: {s['date'][1]}<br/>Due date: {s['due'][1]}<br/>Payment terms: {s['terms'][0]}"
        + ("" if sign else f"<br/>Currency: {s['currency'][0]}"),
        table([["Description", "Qty", "Unit price", "Amount"]] + [[d, q, f"{sign}{p:,.2f}", f"{sign}{a:,.2f}"] for d, q, p, a in s["lines"]], [230, 60, 90, 90]),
        f"Subtotal: {sign}{s['subtotal']:,.2f}<br/>Tax: {sign}{s['tax']:,.2f}<br/><b>Total: {sign}{s['total']:,.2f}</b>",
    ])
    (start, start_text), (end, end_text) = s["valid"]
    save(folder / "contract.pdf", "SUPPLY CONTRACT", [
        f"This contract is between Meridian Finance Group (the Customer) and <b>{s['vendor'][1]}</b> (the Vendor).",
        f"Valid from {start_text} to {end_text}.", f"Payment terms: {s['terms'][1]}", "<b>Agreed rates</b>",
        table([["Item", "Unit price"]] + [[d, f"{p:,.2f}"] for d, p in s["rates"]], [300, 100]),
        f"All prices are in {s['currency'][1]}, are fixed for the life of this contract and exclude tax.",
    ])
    return {
        "title": s["title"], "about": s["about"], "failing_checks": s["failing"],
        "invoice": {
            "vendor": s["vendor"][0], "invoice_number": s["number"], "invoice_date": s["date"][0], "due_date": s["due"][0], "currency": s["currency"][0],
            "line_items": [{"description": d, "quantity": float(q), "unit_price": p, "amount": a} for d, q, p, a in s["lines"]],
            "subtotal": s["subtotal"], "tax": s["tax"], "total": s["total"], "payment_terms": s["terms"][0],
        },
        "contract": {
            "vendor": s["vendor"][1], "currency": s["currency"][1], "rates": [{"description": d, "unit_price": p} for d, p in s["rates"]],
            "payment_terms": s["terms"][1], "valid_from": start, "valid_to": end,
        },
    }


if __name__ == "__main__":
    expected = {key: build(key, s) for key, s in SAMPLES.items()}
    (OUT / "expected.json").write_text(json.dumps(expected, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(expected)} sample pairs to {OUT}")

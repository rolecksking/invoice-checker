# Invoice Checker

Upload an invoice and the matching contract or purchase order. AI reads the fields, plain code checks the invoice against the contract, and anything doubtful goes to a person.

## What it does

- Reads vendor, invoice number, dates, currency, line items, subtotal, tax, total and payment terms from the invoice, and vendor, currency, rates, payment terms and validity dates from the contract.
- Runs nine checks and marks the invoice **Approved** or **Needs review**, with a reason for each failed check.
- Lets a person approve or reject flagged invoices with a note, and records everything in an audit log.
- Includes six sample pairs: clean, math error, price above contract, duplicate, wrong currency, different payment terms.

| Check | Fails when |
|-------|------------|
| Line math | Quantity × unit price differs from the amount by more than 0.01 |
| Totals | Lines don't add up to the subtotal, or subtotal + tax isn't the total |
| Contract rates | A price is above or below the agreed rate, or the item isn't in the contract |
| Vendor | The names differ ("Limited" and "Ltd" are treated as the same) |
| Currency | The invoice and contract use different currencies, such as EUR against USD |
| Payment terms | The terms differ, such as Net 15 against Net 30 ("Net 30" and "30 days" count as the same) |
| Contract dates | The invoice date is outside the contract dates |
| Duplicate | The same vendor and invoice number was recorded before, even if it was rejected |
| Confidence | Any field is below 80%, or a required field is missing |

A check that can't be completed because data is missing **fails**. It never passes silently.

## How it works

```
PDF → text (pdfplumber) → fields (Gemini, strict pydantic schema) → compared with the PDF text
    → nine checks in code → Approved, or Needs review → person decides → audit log (SQLite)
```

- **The AI only copies fields.** It never decides whether an invoice is approved.
- **Confidence isn't just the AI's opinion.** Code looks for each value in the document text. If it isn't there, or it could be read two ways (a date such as 03/04/2026, or a bare "$"), confidence drops and a person looks at it.
- **The invoice and contract are read in separate calls**, so contract prices can't leak into the invoice.

| File | Job |
|------|-----|
| `app.py` | Streamlit pages |
| `invoice_checker/validation.py` | All checks |
| `invoice_checker/schema.py` | Strict field definitions |
| `invoice_checker/extraction.py` | The only file that calls the AI |
| `invoice_checker/grounding.py` | Compares extracted values with the document text |
| `invoice_checker/store.py` | Review queue, audit log, usage limits |

## Run it

Tested with Python 3.12 and 3.14. Needs 3.12 or later.

```bash
python -m venv .venv
.venv\Scripts\activate            # Mac/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
streamlit run app.py
```

The samples work without a key. To read your own PDFs, copy `.env.example` to `.env` and add a Gemini API key from Google AI Studio.

**Deploying to Streamlit Community Cloud:** choose `app.py` as the main file and add `GEMINI_API_KEY` in the app's secrets.

## Tests and eval

```bash
pytest                              # rules, storage, extraction with a fake model, interface
python -m scripts.eval              # all samples, using the saved field values
python -m scripts.eval --live       # reads the sample PDFs with Gemini
python -m scripts.eval --live --save  # also keeps what Gemini returned as the app's saved results
```

**Live eval, 17 December 2026** (`gemini-3.5-flash-lite` and `gemini-2.5-flash`, one run):

| Measure | Result |
|---------|--------|
| Checks correct | 54/54 |
| Planted problems caught | 5/5 |
| False alarms | 0 |
| Fields read correctly | 166/166 |

The samples in the app are the saved results of this run.

The eval reports checks answered correctly, planted problems caught, false alarms and fields read correctly. It always prints where the field values came from.

## Limits

- **Demo only: don't upload real invoices.** Text is sent to Gemini's free tier, which may use it to improve Google's products.
- PDFs need selectable text. Scans aren't supported. Up to 5 MB and 5 pages per file.
- Currencies are compared, not converted. A document that shows two currencies, or only a bare "$", goes to review.
- Payment terms are compared by their wording. Simple forms of "pay within N days" are recognised as equal. Anything more complex, such as "2/10 Net 30", must match word for word or it goes to review.
- Item names must match the contract, apart from case and punctuation. "Desk chair" and "Chair, desk" go to review.
- Discounts, shipping and credit notes aren't handled. An invoice with no tax line goes to review.
- A document could contain text written to mislead the AI. Wrong values that also appear in the document could still get through.
- Six short, invented samples show that the app works. They don't measure accuracy on real invoices.
- There's no sign-in. Each visitor gets a private space through a code in the page address, and anyone with that address can open it. Reviewer names aren't verified.
- SQLite is a local file. On Streamlit Community Cloud it can be wiped on restart, which clears the queue, the audit log and the usage counts.
- Gemini's free tier is often overloaded. The app tries two models, three times each, then asks the user to try again later. The samples don't depend on it.
- Live reading is limited to 5 checks per visitor and 40 in total per day by default.

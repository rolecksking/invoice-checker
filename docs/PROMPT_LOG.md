# Prompt log

> Prompts lightly edited for spelling only.

Builder: Claude Code (Opus 5.5). Reviewer and decision-maker: King. Dates and times are Lagos time.

### 1. 2026-12-17: the brief

<details><summary>Prompt (word for word)</summary>

> IMPORTANT, before anything else:
> - This is a NEW, separate project. Create a new folder called "invoice-checker" next to my other projects (not inside the collab-docs folder) and work only inside it.
> - Do not open, edit, move, commit or deploy anything in the collab-docs project. It is under review and must stay untouched.
> - Set up invoice-checker as its own git repo with its own .gitignore (include .env, secrets, __pycache__, *.db). It will get its own GitHub repo later: rolecksking/invoice-checker.
> - Before you start building, tell me the full path of the new folder so I can confirm it.
>
> Build a small app called "Invoice Checker" that I will deploy publicly and show in job applications.
>
> Purpose: a finance team uploads an invoice (PDF) and the matching contract or purchase order (PDF). The app uses an LLM to extract the key fields, checks the invoice against the contract with plain code, flags exceptions, and sends anything doubtful to a human review queue.
>
> Stack: Python, Streamlit, the Anthropic API (key from an environment variable / Streamlit secrets, never committed), pydantic for the extraction schema, pdfplumber for PDF text. SQLite for the review queue.
>
> Features:
> 1. Upload invoice + contract/PO. Extract fields into a strict schema: vendor, invoice number, dates, line items (description, qty, unit price, amount), subtotal, tax, total, payment terms; from the contract: vendor, agreed rates, payment terms, validity dates.
> 2. Validation in code, not the LLM: line math adds up, totals match, unit prices match contract rates, vendor matches, invoice date inside contract dates, duplicate invoice number check.
> 3. Each extracted field gets a confidence value. Low confidence or any failed check = "Needs review" with a clear reason. All checks pass = "Approved".
> 4. Review queue page: a person can approve or reject a flagged invoice and leave a note. Keep an audit log.
> 5. Include 4 sample document pairs I can click to try: one clean, one with a math error, one with a price above contract rate, one duplicate.
> 6. Tests (pytest) for the validation rules, and a small eval script that runs the samples and reports how many checks were caught correctly.
> 7. README: what it does, how it works, how to run it, and the limits.
>
> Keep it simple and working end to end before adding polish. Keep a docs/PROMPT_LOG.md of my prompts (spelling fixes only) and a docs/DECISIONS.md.
</details>

- **Did:** created the folder and an empty git repo with a `.gitignore`, then stopped for King to confirm the path.

### 2. 2026-12-17: Gemini?

> Can Gemini free key work?

- **Did:** answered yes, with the trade-offs (free-tier privacy terms, quota, overload errors). Nothing built.

### 3. 2026-12-17, ~14:53: go-ahead

> Yes, go ahead with Gemini and start building.

- **Did:** the schema and checks, four sample PDF pairs, PDF reading, the document-text check, the Gemini call, storage, the Streamlit app, tests and the eval script.
- **Went wrong and fixed:**
  - Results appeared below the upload form, off the screen. Seen in a screenshot, and moved next to the samples.
  - One escaping test and one browser-test selector were wrong. The app was right in both cases.
- **Not done:** no real Gemini run yet, because there was no API key.
- **King's decisions:** Gemini instead of Anthropic; the folder path.

### 4. 2026-12-17: live eval

> Key is in .env, run the live eval.

- **Result:** 28/28 checks correct, 3/3 planted problems caught, 0 false alarms, 106/106 fields read correctly.
- **Did:** ran the live eval, recorded real Gemini results for all four samples in place of the hand-written values, and tested uploads in a browser with the live key.
- **Went wrong and fixed:**
  - The first live run crashed: the code imported `httpx`, but this version of the Gemini library uses `httpx2`. The tests had missed it because they replaced the whole Gemini function. New tests replace only the library's client.
  - Both Gemini models were overloaded (503) while recording the samples. Added a third retry round to the app, and made the recording script resume.

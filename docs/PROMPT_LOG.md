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

### 5. 2026-12-17, ~16:00: two more checks, then publish

<details><summary>Prompt (word for word)</summary>

> Before pushing anything, finish these steps in order. Work only in C:\Users\user\projects\invoice-checker. Do not touch collab-docs.
>
> 1. MISSING CHECKS
> I asked for two more checks and I don't see them in your last report:
> - Currency: extract the currency from both the invoice and the contract/PO, and send it to review if they don't match (e.g. EUR invoice against a USD contract).
> - Payment terms: compare the invoice payment terms with the contract terms, and send it to review if they differ (e.g. Net 15 on the invoice vs Net 30 in the contract).
> For each one, add a sample document pair, tests, and include it in the eval. Re-run the live eval with Gemini and update the saved sample results. Update the README (features, checks list, and remove these two from the limits section).
>
> 2. UPLOAD NOTE
> If it's not already there, add a short note on the upload screen: "Use sample or dummy documents only. Free-tier AI processing."
>
> 3. SECRET CHECK (before anything goes public)
> Scan the full git history, every commit and not just the current files, for the Gemini key or any other secret. Confirm .env was never committed. Show me the commands you ran and their output.
>
> 4. FINAL CHECK
> Run all automated tests and browser checks again and confirm they pass.
>
> 5. REPORT
> Tell me:
> - the live eval results (checks correct, problems caught, false alarms, fields read correctly), including anything Gemini got wrong
> - the secret scan result
> - the test results
>
> 6. PUSH (only if steps 1–4 are all clean)
> Create the public GitHub repo rolecksking/invoice-checker and push. Add a short description and these topics: python, streamlit, llm, gemini, document-processing, automation.
>
> 7. DEPLOY STEPS
> Give me the exact steps to deploy on share.streamlit.io: which repo, branch and file to pick, the Python version if it matters, and the exact format for pasting GEMINI_API_KEY into the app's secrets. Make sure requirements.txt has everything Streamlit Cloud needs.
>
> Keep updating docs/PROMPT_LOG.md (my prompts, spelling fixes only) and docs/DECISIONS.md.
</details>

- **Did:** added the currency and payment terms checks, each with a sample pair and tests; added the upload note; re-ran the live eval and saved its results as the app's samples; tested on Python 3.12 (Streamlit Cloud's default) as well as 3.14; scanned the git history for secrets before publishing.
- **Note:** the two checks had been listed as known gaps in the README. This was the first prompt in this log to ask for them.
- **Live eval:** 54/54 checks correct, 5/5 planted problems caught, 0 false alarms, 166/166 fields read correctly. Gemini was busy for most of the run, and one sample needed a second attempt.
- **King's decisions:** the two checks; the upload note wording; publish only after a clean secret scan and tests; the repo name and topics.

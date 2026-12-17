# Decision log

"King" means the decision was King's. The rest are Claude Code's choices, open to change.

| # | Decision | Options considered | Why |
|---|----------|--------------------|-----|
| 1 | Separate project and git repo next to the others | — | King: collab-docs is under review and must stay untouched |
| 2 | Python, Streamlit, pydantic, pdfplumber, SQLite | — | King's choice |
| 3 | Gemini free tier instead of the Anthropic API | Anthropic (the original plan) | King asked whether a free Gemini key would work, then chose it. The AI call sits in one file, so switching back is a small change |
| 4 | All checks in code, none by the AI | — | King's requirement |
| 5 | A check with missing data fails | Skip it | Skipping could approve an invoice nobody checked |
| 6 | Confidence is capped by a check against the document text | Trust the AI's own score | An AI can be confidently wrong. A value that isn't in the document should reach a person |
| 7 | Separate AI calls for invoice and contract | One call for both | One call could copy the contract's rate into the invoice and hide an overcharge |
| 8 | Prices below the contract rate also need review | Flag only higher prices | King's rule is that prices must match |
| 9 | Duplicate = same vendor and same number, ignoring case and punctuation | Number only | Two vendors can both use "1001" |
| 10 | Decimal arithmetic, 0.01 tolerance on sums, none on rates | Floats | Avoids rounding errors, while allowing normal cent rounding |
| 11 | "Ltd" = "Limited", but "Ltd" ≠ "Inc" | Ignore company suffixes | They can be different legal companies |
| 12 | Each visitor has a separate space | One shared queue | It's public: visitors shouldn't see each other's invoices or trigger each other's duplicate check |
| 13 | Samples use saved field values, with a live button | Always call the AI | Samples keep working when the free quota runs out. The source is always shown |
| 14 | Reviewer name and note are required | Optional note | An approval without a reason is little use in an audit log |
| 15 | The database blocks edits and deletes in the audit log | Rely on the app | Protects the log from a bug in the app. Someone with the database file could still get around it |
| 16 | Daily limits on live checks | None | One visitor shouldn't use up the whole free quota |
| 17 | Currency isn't extracted and payment terms aren't compared | Add both | Not in the requested fields or checks. Listed under Limits |
| 18 | Three rounds over two models, waiting 2 s and then 6 s | Two rounds | Both models returned 503 (overloaded) during the first live runs, and two rounds weren't always enough |

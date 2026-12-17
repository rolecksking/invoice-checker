"""Records one real Gemini run per sample, so the public demo can show it without using quota.

Run: python -m scripts.save_samples
Results are saved exactly as returned (after the document check), right or wrong.
"""

import json
from datetime import date

from dotenv import load_dotenv

from invoice_checker.extraction import extract_pair
from invoice_checker.pdf import read_pdf
from invoice_checker.samples import ROOT, load_samples

if __name__ == "__main__":
    load_dotenv()
    for key, sample in load_samples().items():
        inv, con, model = extract_pair(read_pdf(sample.pdf("invoice")), read_pdf(sample.pdf("contract")))
        data = {"source": f"{model}, saved {date.today()}", "invoice": inv.model_dump(), "contract": con.model_dump()}
        (ROOT / key / "extraction.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{key}: {model}")

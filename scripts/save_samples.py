"""Records one real Gemini run per sample, so the public demo can show it without using quota.

python -m scripts.save_samples           only samples that aren't recorded yet
python -m scripts.save_samples --force   all of them
Results are saved exactly as returned (after the document check), right or wrong.
"""

import json
import sys
import time
from datetime import date

from dotenv import load_dotenv

from invoice_checker.extraction import ExtractionError, extract_pair
from invoice_checker.pdf import read_pdf
from invoice_checker.samples import ROOT, load_samples

TRIES = 5


def main() -> int:
    load_dotenv()
    missing = 0
    for key, sample in load_samples().items():
        path = ROOT / key / "extraction.json"
        if path.exists() and "--force" not in sys.argv:
            print(f"{key}: already recorded")
            continue
        for attempt in range(1, TRIES + 1):
            try:
                inv, con, model = extract_pair(read_pdf(sample.pdf("invoice")), read_pdf(sample.pdf("contract")))
            except ExtractionError as e:
                print(f"{key}: try {attempt} failed: {e}", flush=True)
                if attempt < TRIES:
                    time.sleep(15 * attempt)
                continue
            data = {"source": f"{model}, saved {date.today()}", "invoice": inv.model_dump(), "contract": con.model_dump()}
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"{key}: {model}", flush=True)
            break
        else:
            missing += 1
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())

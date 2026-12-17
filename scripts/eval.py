"""Runs the samples and reports how many checks gave the right answer.

python -m scripts.eval          uses the saved extractions (free, no key needed)
python -m scripts.eval --live   reads the PDFs with Gemini (uses quota)
python -m scripts.eval --live --save   also keeps what Gemini returned, right or wrong, as the app's saved results

If Gemini is too busy to answer, the sample is tried again. A wrong answer is never retried.
"""

import argparse
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from invoice_checker.extraction import ExtractionError, extract_pair
from invoice_checker.pdf import read_pdf
from invoice_checker.samples import HAND_WRITTEN, load_samples, save_extraction
from invoice_checker.schema import iter_fields
from invoice_checker.store import Store
from invoice_checker.validation import CHECK_LABELS, normalise

BUSY_TRIES = 6


def same(got, want) -> bool:
    return normalise(got) == normalise(want) if isinstance(want, str) and isinstance(got, str) else got == want


def flat(data: dict, prefix="") -> dict:
    out = {}
    for key, value in data.items():
        name = f"{prefix}{key.replace('_', ' ')}"
        if isinstance(value, list):
            for i, item in enumerate(value, 1):
                out |= flat(item, f"{'line' if key == 'line_items' else 'rate'} {i} ")
        else:
            out[name] = value
    return out


def read_live(sample):
    texts = read_pdf(sample.pdf("invoice")), read_pdf(sample.pdf("contract"))
    for attempt in range(1, BUSY_TRIES + 1):
        try:
            return extract_pair(*texts)
        except ExtractionError as e:
            print(f"{sample.title}: try {attempt} failed: {e}", flush=True)
            if attempt == BUSY_TRIES:
                raise
            time.sleep(15 * attempt)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--live", action="store_true", help="call Gemini instead of using saved extractions")
    parser.add_argument("--save", action="store_true", help="with --live: keep the results for the app's samples")
    args = parser.parse_args()
    if args.save and not args.live:
        parser.error("--save needs --live")
    load_dotenv()
    sys.stdout.reconfigure(encoding="utf-8")

    checks_ok = checks_all = fields_ok = fields_all = caught = planted = false_alarms = errors = 0
    sources = set()
    with tempfile.TemporaryDirectory() as folder:
        store = Store(Path(folder) / "eval.db")
        store.open_workspace("eval")
        for key, sample in load_samples().items():
            want = {("invoice", k): v for k, v in flat(sample.expected_invoice).items()}
            want |= {("contract", k): v for k, v in flat(sample.expected_contract).items()}
            try:
                inv, con, source = read_live(sample) if args.live else sample.saved()
            except ExtractionError as e:
                print(f"ERROR {sample.title}: {e}")
                errors += 1  # counts as every check and field wrong
                checks_all += len(CHECK_LABELS)
                fields_all += len(want)
                planted += len(sample.failing_checks)
                continue
            sources.add(source)
            if args.save:
                save_extraction(sample, inv, con, f"{source}, saved {date.today()}")
            got = {(doc, k): f.value for doc, m in (("invoice", inv), ("contract", con)) for k, f in iter_fields(m)}
            wrong = [k for k in want.keys() | got.keys() if k not in want or k not in got or not same(got[k], want[k])]
            fields_all += len(want.keys() | got.keys())
            fields_ok += len(want.keys() | got.keys()) - len(wrong)

            _, result = store.check_and_save("eval", inv, con, source, key)
            print(f"\n{sample.title}: {result.status}")
            for check in result.checks:
                planned = check.id in sample.failing_checks
                right = check.passed != planned
                checks_all += 1
                checks_ok += right
                planted += planned
                caught += planned and not check.passed
                false_alarms += not planned and not check.passed
                if planned or not right:
                    print(f"  {'OK   ' if right else 'WRONG'} {check.label}: {check.reason}")
            for doc, name in sorted(wrong):
                print(f"  WRONG FIELD {doc} {name}: got {got.get((doc, name))!r}, expected {want.get((doc, name))!r}")

    print(f"\nExtractions from: {', '.join(sorted(sources)) or 'none'}")
    if HAND_WRITTEN in sources:
        print("NOTE: hand-written answers were used, so this tests the rules only, not the AI.")
    print(f"Checks correct:         {checks_ok}/{checks_all}")
    print(f"Planted problems caught: {caught}/{planted}")
    print(f"False alarms:           {false_alarms}")
    print(f"Fields extracted right: {fields_ok}/{fields_all}")
    return 0 if checks_ok == checks_all and fields_ok == fields_all and not errors else 1


if __name__ == "__main__":
    sys.exit(main())

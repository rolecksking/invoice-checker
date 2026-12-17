"""The sample document pairs, their correct answers, and saved extractions.

A saved extraction is either a real model run (scripts/eval.py --live --save) or, if none has been
recorded, the hand-written correct answers. `source` always says which, and the app shows it.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from .schema import Contract, Invoice

ROOT = Path(__file__).parent.parent / "samples"
HAND_WRITTEN = "hand-written answers"
# The duplicate sample needs an earlier record to clash with.
EARLIER_INVOICE = {"vendor": "Harbour Freight Logistics Ltd", "number": "HFL-3302", "recorded": "2026-02-23"}


@dataclass(frozen=True)
class Sample:
    key: str
    title: str
    about: str
    failing_checks: set[str]
    expected_invoice: dict
    expected_contract: dict

    def pdf(self, which: str) -> bytes:
        return (ROOT / self.key / f"{which}.pdf").read_bytes()

    def saved(self) -> tuple[Invoice, Contract, str]:
        path = ROOT / self.key / "extraction.json"
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            return Invoice.model_validate(data["invoice"]), Contract.model_validate(data["contract"]), data["source"]
        return (
            Invoice.model_validate(_with_confidence(self.expected_invoice)),
            Contract.model_validate(_with_confidence(self.expected_contract)),
            HAND_WRITTEN,
        )


def save_extraction(sample: Sample, inv: Invoice, con: Contract, source: str) -> None:
    data = {"source": source, "invoice": inv.model_dump(), "contract": con.model_dump()}
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    (ROOT / sample.key / "extraction.json").write_text(text, encoding="utf-8", newline="\n")


def _with_confidence(data: dict) -> dict:
    return {k: [_with_confidence(x) for x in v] if isinstance(v, list) else {"value": v, "confidence": 1.0} for k, v in data.items()}


def load_samples() -> dict[str, Sample]:
    data = json.loads((ROOT / "expected.json").read_text(encoding="utf-8"))
    return {
        key: Sample(key, s["title"], s["about"], set(s["failing_checks"]), s["invoice"], s["contract"])
        for key, s in data.items()
    }

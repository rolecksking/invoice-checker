"""Checks extracted values against the document text.

An LLM can be confidently wrong, so its own confidence score is only an upper limit. If a value
doesn't appear in the text, or a date could be read two ways, the confidence is lowered in code,
which sends the invoice to a person.
"""

import re
from datetime import date
from decimal import Decimal
from typing import TypeVar

from .schema import DateField, NumberField, Strict, iter_fields
from .validation import normalise

NOT_FOUND = 0.3
AMBIGUOUS = 0.5

_MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_NUMBER = re.compile(r"(?<![\w.,])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![\w]|[.,]\d)")


def _day(y, m, d) -> date | None:
    try:
        return date(int(y), int(m), int(d))
    except ValueError:
        return None


def numbers_in(text: str) -> set[Decimal]:
    # Detach currency codes and signs so "USD1,200.00", "$5" and "10%" all count.
    text = re.sub(r"(?<=\d)(?=[A-Za-z%])|(?<=[A-Za-z])(?=\d)|[$€£₦%]", " ", text)
    return {Decimal(m.group().replace(",", "")) for m in _NUMBER.finditer(text)}


def dates_in(text: str) -> tuple[set[date], set[date]]:
    """Returns (clear dates, dates that could be read two ways such as 03/04/2026)."""
    clear, unclear = set(), set()
    low = text.casefold()
    for y, m, d in re.findall(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b", low):
        clear.add(_day(y, m, d))
    for d, m, y in re.findall(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?[\s-]+(?:of\s+)?{_MONTH}[\s,-]+(\d{{4}})\b", low):
        clear.add(_day(y, _MONTHS[m], d))
    for m, d, y in re.findall(rf"\b{_MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", low):
        clear.add(_day(y, _MONTHS[m], d))
    for a, b, y in re.findall(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b", low):
        options = {_day(y, a, b), _day(y, b, a)} - {None}
        (unclear if len(options) > 1 else clear).update(options)
    return clear - {None}, unclear


def contains_text(value: str, text: str) -> bool:
    key = normalise(value)
    return bool(key) and f" {key} " in f" {normalise(text)} "


M = TypeVar("M", bound=Strict)


def ground(model: M, text: str) -> M:
    """A copy of the extraction with confidence lowered for anything the text doesn't support."""
    model = model.model_copy(deep=True)
    numbers = numbers_in(text)
    clear, unclear = dates_in(text)
    for _, field in iter_fields(model):
        if field.value is None:
            limit = 0.0
        elif isinstance(field, DateField):
            day = field.as_date()
            limit = 1.0 if day in clear else AMBIGUOUS if day in unclear else NOT_FOUND
        elif isinstance(field, NumberField):
            limit = 1.0 if Decimal(str(field.value)) in numbers else NOT_FOUND
        else:
            limit = 1.0 if contains_text(field.value, text) else NOT_FOUND
        field.confidence = min(field.confidence, limit)
    return model

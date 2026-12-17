"""Strict shapes for what the LLM may return. Unknown keys and wrong types are rejected."""

from collections.abc import Iterator
from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class _Extracted(Strict):
    confidence: float = Field(ge=0, le=1, allow_inf_nan=False, description="0 to 1: how sure you are")


class TextField(_Extracted):
    value: str | None = Field(description="Exactly as printed, or null if absent")


class NumberField(_Extracted):
    value: float | None = Field(allow_inf_nan=False, description="Plain number, or null if absent")


class DateField(_Extracted):
    value: str | None = Field(description="YYYY-MM-DD, or null if absent")

    def as_date(self) -> date | None:
        try:
            return date.fromisoformat(self.value) if self.value else None
        except ValueError:
            return None


class CurrencyField(_Extracted):
    value: str | None = Field(description="Three-letter code such as USD, or null if no currency is shown")


class LineItem(Strict):
    description: TextField
    quantity: NumberField
    unit_price: NumberField
    amount: NumberField


class Invoice(Strict):
    vendor: TextField
    invoice_number: TextField
    invoice_date: DateField
    due_date: DateField
    currency: CurrencyField
    line_items: list[LineItem]
    subtotal: NumberField
    tax: NumberField
    total: NumberField
    payment_terms: TextField


class Rate(Strict):
    description: TextField
    unit_price: NumberField


class Contract(Strict):
    vendor: TextField
    currency: CurrencyField
    rates: list[Rate]
    payment_terms: TextField
    valid_from: DateField
    valid_to: DateField


AnyField = TextField | NumberField | DateField | CurrencyField


def iter_fields(model: BaseModel, prefix: str = "") -> Iterator[tuple[str, AnyField]]:
    """Every extracted field with a readable name, e.g. 'line 2 unit price'."""
    for name in type(model).model_fields:
        value = getattr(model, name)
        label = f"{prefix}{name.replace('_', ' ')}"
        if isinstance(value, list):
            word = "line" if name == "line_items" else "rate"
            for i, item in enumerate(value, 1):
                yield from iter_fields(item, f"{word} {i} ")
        else:
            yield label, value

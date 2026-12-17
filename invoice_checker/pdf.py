"""PDF bytes -> text, with limits that suit a public demo."""

import io

import pdfplumber

MAX_BYTES = 5_000_000
MAX_PAGES = 5
MAX_CHARS = 20_000


class PdfError(ValueError):
    """Safe to show to the user."""


def read_pdf(data: bytes, name: str = "The file") -> str:
    if len(data) > MAX_BYTES:
        raise PdfError(f"{name} is larger than {MAX_BYTES // 1_000_000} MB.")
    if b"%PDF-" not in data[:1024]:
        raise PdfError(f"{name} isn't a PDF.")
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) > MAX_PAGES:
                raise PdfError(f"{name} has more than {MAX_PAGES} pages.")
            text = "\n\n".join(page.extract_text() or "" for page in pdf.pages).strip()
    except PdfError:
        raise
    except Exception as e:  # pdfminer raises many types for damaged or locked files
        raise PdfError(f"{name} couldn't be read. It may be damaged or password-protected.") from e
    if not text:
        raise PdfError(f"{name} has no readable text. Scanned documents aren't supported.")
    if len(text) > MAX_CHARS:
        raise PdfError(f"{name} has too much text (over {MAX_CHARS:,} characters).")
    return text

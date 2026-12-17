"""Invoice Checker: the Streamlit interface. Rules live in invoice_checker/validation.py."""

import json
import os
import re
import uuid
from itertools import batched
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from pydantic import ValidationError

from invoice_checker.extraction import ExtractionError, extract_pair, has_api_key
from invoice_checker.pdf import MAX_BYTES, MAX_PAGES, PdfError, read_pdf
from invoice_checker.samples import HAND_WRITTEN, load_samples
from invoice_checker.schema import Contract, Invoice, iter_fields
from invoice_checker.store import ReviewError, Store
from invoice_checker.text import plain
from invoice_checker.validation import APPROVED, CHECK_LABELS, NEEDS_REVIEW

st.set_page_config(page_title="Invoice Checker", page_icon="🧾", layout="wide")
load_dotenv(Path(__file__).parent / ".env")
try:  # Streamlit Cloud keeps settings in its secrets store
    for name in ("GEMINI_API_KEY", "GEMINI_MODELS", "LIVE_RUNS_PER_VISITOR", "LIVE_RUNS_PER_DAY", "DB_PATH"):
        if name in st.secrets:
            os.environ[name] = str(st.secrets[name])
except FileNotFoundError:
    pass

PER_VISITOR = int(os.environ.get("LIVE_RUNS_PER_VISITOR", "5"))
PER_DAY = int(os.environ.get("LIVE_RUNS_PER_DAY", "40"))


@st.cache_resource
def get_store(path: str) -> Store:
    return Store(path)


def get_workspace() -> str:
    """A private space per visitor, kept in the address so a page refresh doesn't lose it."""
    workspace = st.query_params.get("ws", "")
    if not re.fullmatch(r"[0-9a-f]{32}", workspace):
        workspace = st.session_state.get("ws") or uuid.uuid4().hex
        st.query_params["ws"] = workspace
    if st.session_state.get("ws") != workspace:
        st.session_state["ws"] = workspace
        st.session_state.pop("shown", None)
    store.open_workspace(workspace)
    return workspace


def show_fields(item: dict) -> None:
    for title, kind, key in (("Invoice", Invoice, "invoice"), ("Contract", Contract, "contract")):
        rows = [
            {"Field": name.capitalize(), "Value": "not found" if f.value is None else f"{f.value:,.10g}" if isinstance(f.value, float) else f.value, "Confidence": f.confidence}
            for name, f in iter_fields(kind.model_validate_json(item[key]))
        ]
        st.markdown(f"**{title}**")
        st.dataframe(
            rows, hide_index=True, width="stretch",
            column_config={"Confidence": st.column_config.ProgressColumn(format="percent", min_value=0, max_value=1)},
        )


def show_result(item: dict) -> None:
    result = json.loads(item["result"])
    failed = [c for c in result["checks"] if not c["passed"]]
    passed = [c for c in result["checks"] if c["passed"]]
    if result["status"] == APPROVED:
        st.success("**Approved.** All checks passed.", icon="✅")
    else:
        st.warning(f"**Needs review.** {len(failed)} of {len(result['checks'])} checks failed.", icon="⚠️")
    for check in failed:
        st.markdown(f"❌ **{CHECK_LABELS[check['id']]}**  \n{plain(check['reason'])}")
    for check in passed:
        st.markdown(f"✅ {CHECK_LABELS[check['id']]}")
    with st.expander("Extracted fields and confidence"):
        st.caption(f"Read by: {item['source']}")
        try:
            show_fields(item)
        except ValidationError:
            st.caption("This invoice was read by an older version of the app, so its fields can't be shown.")


def save(inv: Invoice, con: Contract, source: str, sample: str) -> None:
    st.session_state["shown"], result = store.check_and_save(workspace, inv, con, source, sample)
    st.toast(f"**{result.status}.** See the result below the samples.", icon="✅" if result.status == APPROVED else "⚠️")


def check_documents(invoice_pdf: bytes, contract_pdf: bytes, sample: str = "") -> None:
    """Reads both files before using up a live run, so a bad file costs nothing."""
    try:
        texts = read_pdf(invoice_pdf, "The invoice"), read_pdf(contract_pdf, "The contract")
        blocked = store.reserve_live_run(workspace, PER_VISITOR, PER_DAY)
        if blocked:
            st.error(blocked)
            return
        with st.spinner("Reading both documents…"):
            inv, con, model = extract_pair(*texts)
    except (PdfError, ExtractionError) as e:
        st.error(str(e))
        return
    save(inv, con, f"{model} (live)", sample)


def show_latest() -> None:
    item = next((i for i in store.invoices(workspace) if i["id"] == st.session_state.get("shown")), None)
    if not item:
        return
    with st.container(border=True):
        st.subheader(f"Result: {plain(item['number'] or 'no number')} from {plain(item['vendor'] or 'unknown vendor')}")
        show_result(item)
        if item["status"] == NEEDS_REVIEW:
            st.page_link(review_page, label="Open the review queue", icon="📋")


def page_check() -> None:
    st.title("Invoice Checker")
    st.write("Upload an invoice and its contract. AI reads the fields, then fixed rules check them. Anything doubtful goes to a person.")
    live = has_api_key()

    st.subheader("Try a sample")
    for row in batched(samples.values(), 3):
        for column, sample in zip(st.columns(3), row):
            with column.container(border=True, height="stretch"):
                st.markdown(f"**{sample.title}**")
                st.caption(sample.about)
                with st.container(horizontal=True):
                    if st.button("Run sample", key=f"run-{sample.key}"):
                        inv, con, source = sample.saved()
                        save(inv, con, f"saved result: {source}", sample.key)
                    if st.button("Run live", key=f"live-{sample.key}", disabled=not live, help="Sends the sample PDFs to Gemini now"):
                        st.session_state.pop("shown", None)
                        check_documents(sample.pdf("invoice"), sample.pdf("contract"), sample.key)
    with st.popover("Download the sample PDFs"):
        for sample in samples.values():
            with st.container(horizontal=True):
                for which in ("invoice", "contract"):
                    st.download_button(f"{sample.title}: {which}", sample.pdf(which), f"{sample.key}-{which}.pdf", "application/pdf", key=f"dl-{sample.key}-{which}")
    origin = "hand-written field values" if any(s.saved()[2] == HAND_WRITTEN for s in samples.values()) else "field values saved from a real Gemini run"
    st.caption(f"“Run sample” uses {origin}. The checks always run fresh.")
    result_area = st.container()  # filled last, but shown here so the result is next to the button

    st.subheader("Check your own")
    st.info("**Use sample or dummy documents only. Free-tier AI processing.** The text is sent to Google Gemini, which may use it to improve its products.", icon="🔒")
    if not live:
        st.caption("Live reading is off because no API key is set. The samples still work.")
    with st.form("upload", border=True):
        left, right = st.columns(2)
        limits = f"PDF with selectable text, up to {MAX_BYTES // 1_000_000} MB and {MAX_PAGES} pages"
        invoice_pdf = left.file_uploader("Invoice", type="pdf", help=limits)
        contract_pdf = right.file_uploader("Contract or purchase order", type="pdf", help=limits)
        if st.form_submit_button("Check invoice", type="primary", disabled=not live):
            st.session_state.pop("shown", None)
            if invoice_pdf and contract_pdf:
                check_documents(invoice_pdf.getvalue(), contract_pdf.getvalue())
            else:
                st.error("Please add both an invoice and a contract.")

    with result_area:
        show_latest()


def page_review() -> None:
    st.title("Review queue")
    if message := st.session_state.pop("decided", None):
        st.success(message)
    queue = store.invoices(workspace, NEEDS_REVIEW)
    if not queue:
        st.info("Nothing is waiting for review. Run a sample with a problem to see one here.")
        return
    st.write(f"{len(queue)} waiting for a decision, newest first.")
    for item in queue:
        with st.expander(f"#{item['id']} · {plain(item['number'] or 'no number')} · {plain(item['vendor'] or 'unknown vendor')}", expanded=item is queue[0]):
            show_result(item)
            with st.form(f"decide-{item['id']}"):
                name = st.text_input("Your name", max_chars=80, key=f"name-{item['id']}")
                note = st.text_area("Note", max_chars=1000, key=f"note-{item['id']}", placeholder="Why are you approving or rejecting this?")
                left, right = st.columns(2)
                approve = left.form_submit_button("Approve", type="primary", width="stretch")
                reject = right.form_submit_button("Reject", width="stretch")
            if approve or reject:
                try:
                    store.decide(workspace, item["id"], approve, name, note)
                except ReviewError as e:
                    st.error(str(e))
                else:
                    st.session_state["decided"] = f"Invoice #{item['id']} was {'approved' if approve else 'rejected'}."
                    st.rerun()


def page_history() -> None:
    st.title("History and audit log")
    st.subheader("Invoices")
    st.dataframe(
        [{"ID": i["id"], "Checked (UTC)": i["created_at"], "Vendor": i["vendor"], "Invoice": i["number"], "Status": i["status"], "Read by": i["source"]} for i in store.invoices(workspace)],
        hide_index=True, width="stretch",
    )
    st.subheader("Audit log")
    st.caption("Entries can be added but not changed or deleted. Names are typed in, not verified, because the demo has no sign-in.")
    st.dataframe(
        [{"Time (UTC)": a["at"], "Invoice ID": a["invoice_id"], "Invoice": a["number"], "By": a["actor"], "Action": a["action"], "Note": a["note"]} for a in store.audit(workspace)],
        hide_index=True, width="stretch",
    )


store = get_store(os.environ.get("DB_PATH", str(Path(__file__).parent / "invoice_checker.db")))
workspace = get_workspace()
samples = load_samples()
review_page = st.Page(page_review, title="Review queue", icon="📋", url_path="review")
current = st.navigation([
    st.Page(page_check, title="Check an invoice", icon="🧾", default=True),
    review_page,
    st.Page(page_history, title="History", icon="🕘", url_path="history"),
])
st.sidebar.caption("This is your own private demo space. It may be cleared when the app restarts.")
current.run()

from __future__ import annotations

import json
import os

import pandas as pd
import requests
import streamlit as st


BACKEND_URL = os.getenv("STREAMLIT_BACKEND_URL", "http://localhost:8000")
MAX_FILES = 3
PROVIDER_DEFAULTS = {
    "OpenAI": {"provider": "openai", "model": "gpt-4.1-mini", "base_url": ""},
    "OpenRouter": {"provider": "openrouter", "model": "openai/gpt-4.1-mini", "base_url": "https://openrouter.ai/api/v1"},
}


st.set_page_config(
    page_title="Document Intelligence System",
    page_icon=":page_facing_up:",
    layout="wide",
)

st.markdown(
    """
    <style>
    .info-card {
        min-height: 14.2rem;
        padding: 1.25rem 1.35rem;
        border-radius: 24px;
        background: linear-gradient(180deg, #fff8f5 0%, #fff2ec 100%);
        border: 1px solid rgba(255, 99, 71, 0.14);
        box-shadow: 0 16px 40px rgba(15, 23, 42, 0.06);
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }
    .info-card-wrap {
        padding-top: 0.75rem;
        padding-bottom: 1.35rem;
    }
    .info-card__section + .info-card__section {
        margin-top: 1rem;
        padding-top: 1rem;
        border-top: 1px solid rgba(148, 163, 184, 0.18);
    }
    .info-card__label {
        margin: 0 0 0.3rem 0;
        font-size: 0.92rem;
        color: #475569;
    }
    .info-card__value {
        margin: 0;
        font-size: 2rem;
        line-height: 1.1;
        font-weight: 700;
        color: #1f2a44;
        letter-spacing: -0.04em;
    }
    .info-card__subvalue {
        margin: 0.35rem 0 0 0;
        font-size: 0.98rem;
        color: #ff5a5f;
        font-weight: 600;
    }
    .info-card__text {
        margin: 0;
        font-size: 1.05rem;
        line-height: 1.4;
        color: #24324a;
        font-weight: 600;
    }
    [class*="st-key-remove_text_"] button {
        min-height: 1.9rem;
        height: 1.9rem;
        padding: 0 0.55rem;
        color: #111111;
        border-radius: 10px;
        line-height: 1;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Document Intelligence System")
st.caption(
    "Upload up to 3 business documents and get structured extraction, mismatch detection, and a concise AI summary."
)

with st.sidebar:
    st.subheader("Connection")
    st.code(BACKEND_URL)
    provider_label = st.selectbox("Provider", ["OpenAI", "OpenRouter"], index=0)
    provider_defaults = PROVIDER_DEFAULTS[provider_label]
    api_key_input = st.text_input(
        f"{provider_label} API key",
        type="password",
        placeholder="Enter your API key",
        help="Used only for this request. Leave blank to use the server-side default key when available.",
    )
    model_input = st.text_input("Model", value=provider_defaults["model"])
    if provider_label == "OpenRouter":
        base_url_input = st.text_input("Base URL", value=provider_defaults["base_url"])
    else:
        base_url_input = ""
    st.caption("Supported files: `.txt`, `.pdf`, `.docx`.")
    st.caption("Current plan: up to 3 files.")

if "text_slots" not in st.session_state:
    st.session_state.text_slots = 1

hero_left, hero_right = st.columns([2.2, 1])
with hero_left:
    st.subheader("Import Documents")
    input_tab_upload, input_tab_text = st.tabs(["Upload files", "Text"])

    with input_tab_upload:
        uploaded_files = st.file_uploader(
            "Drop files here or browse",
            type=["txt", "pdf", "docx"],
            accept_multiple_files=True,
            help="Invoices, receipts, contracts, or related business documents.",
        )

    raw_text_inputs = []
    with input_tab_text:
        text_header_left, text_header_right = st.columns([4, 1])
        with text_header_left:
            st.caption(f"Text inputs: {st.session_state.text_slots}/{MAX_FILES}")
        with text_header_right:
            if st.button("+ Add text", key="add_text_slot", use_container_width=True):
                if st.session_state.text_slots < MAX_FILES:
                    st.session_state.text_slots += 1
                    st.rerun()

        for index in range(st.session_state.text_slots):
            row_left, row_right = st.columns([8, 0.6])
            with row_left:
                st.caption(f"Document text #{index + 1}")
            with row_right:
                if index > 0 and st.button("−", key=f"remove_text_{index}"):
                    keys_to_shift = [f"raw_text_{slot}" for slot in range(index, st.session_state.text_slots - 1)]
                    for slot_key_index, slot_key in enumerate(keys_to_shift, start=index):
                        next_key = f"raw_text_{slot_key_index + 1}"
                        st.session_state[slot_key] = st.session_state.get(next_key, "")
                    st.session_state.pop(f"raw_text_{st.session_state.text_slots - 1}", None)
                    st.session_state.text_slots -= 1
                    st.rerun()

            value = st.text_area(
                "",
                height=120,
                key=f"raw_text_{index}",
                placeholder="Paste raw text here if you do not want to upload a file.",
                label_visibility="collapsed",
            )
            if value.strip():
                raw_text_inputs.append(value.strip())

with hero_right:
    file_count = len(uploaded_files or [])
    text_count = len(raw_text_inputs)
    total_count = file_count + text_count
    status_text = "Ready to process" if total_count else "Waiting for upload"
    st.markdown(
        f"""
        <div class="info-card-wrap">
            <div class="info-card">
                <div class="info-card__section">
                    <p class="info-card__label">Documents ready</p>
                    <p class="info-card__value">{min(total_count, MAX_FILES)}</p>
                    <p class="info-card__subvalue">Max {MAX_FILES} documents</p>
                </div>
                <div class="info-card__section">
                    <p class="info-card__label">Accepted types</p>
                    <p class="info-card__text">TXT / PDF / DOCX / Raw text</p>
                </div>
                <div class="info-card__section">
                    <p class="info-card__label">Provider</p>
                    <p class="info-card__text">{provider_label}</p>
                </div>
                <div class="info-card__section">
                    <p class="info-card__label">Status</p>
                    <p class="info-card__text">{status_text}</p>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

if uploaded_files:
    preview_cols = st.columns(min(len(uploaded_files), MAX_FILES))
    for index, uploaded_file in enumerate(uploaded_files[:MAX_FILES]):
        with preview_cols[index]:
            st.markdown(f"**{uploaded_file.name}**")
            st.caption(f"{(uploaded_file.size or 0) / 1024:.1f} KB")
            st.caption(uploaded_file.type or "application/octet-stream")

if total_count > MAX_FILES:
    st.warning("Only 3 documents can be processed right now. Extra capacity can be offered in a VIP plan later.")

process_clicked = st.button("Process Documents", type="primary", use_container_width=True)

if process_clicked:
    if total_count == 0:
        st.error("Please upload at least one file or paste raw text.")
    elif total_count > MAX_FILES:
        st.error("Please keep the input to 3 documents or fewer.")
    else:
        with st.spinner("Processing documents..."):
            try:
                multipart_files = []
                for uploaded_file in (uploaded_files or [])[:MAX_FILES]:
                    multipart_files.append(
                        (
                            "files",
                            (
                                uploaded_file.name,
                                uploaded_file.getvalue(),
                                uploaded_file.type or "application/octet-stream",
                            ),
                        )
                    )

                headers = {"x-llm-provider": provider_defaults["provider"]}
                if api_key_input.strip():
                    headers["x-openai-api-key"] = api_key_input.strip()
                if model_input.strip():
                    headers["x-llm-model"] = model_input.strip()
                if base_url_input.strip():
                    headers["x-llm-base-url"] = base_url_input.strip()

                payload = {}
                if raw_text_inputs:
                    payload["texts_json"] = json.dumps(raw_text_inputs[:MAX_FILES])

                response = requests.post(
                    f"{BACKEND_URL}/api/process",
                    data=payload,
                    files=multipart_files,
                    headers=headers,
                    timeout=180,
                )
                response.raise_for_status()
                result = response.json()
            except requests.RequestException as exc:
                message = str(exc)
                if exc.response is not None:
                    try:
                        payload = exc.response.json()
                        detail = payload.get("detail")
                        if detail:
                            message = str(detail)
                    except ValueError:
                        pass
                st.error(f"Backend request failed: {message}")
            else:
                st.success("Processing completed.")

                overview_tab, documents_tab, raw_tab = st.tabs(["Overview", "Documents", "Raw JSON"])

                with overview_tab:
                    top_col1, top_col2, top_col3 = st.columns(3)
                    top_col1.metric("Documents", len(result["documents"]))
                    top_col2.metric("Issues", len(result["issues"]))
                    top_col3.metric("Status", "Needs review" if result["issues"] else "Aligned")

                    st.subheader("AI Summary")
                    st.write(result["summary"])

                    st.subheader("Validation Report")
                    if result["issues"]:
                        issue_rows = [
                            {
                                "Issue": issue["issue_type"],
                                "Severity": issue["severity"],
                                "Message": issue["message"],
                                "Documents": ", ".join(issue["documents"]),
                            }
                            for issue in result["issues"]
                        ]
                        st.dataframe(
                            pd.DataFrame(issue_rows),
                            use_container_width=True,
                            hide_index=True,
                        )
                    else:
                        st.info("No mismatches detected across the uploaded documents.")

                with documents_tab:
                    for document in result["documents"]:
                        with st.container(border=True):
                            head_col1, head_col2 = st.columns([3, 1])
                            with head_col1:
                                st.subheader(f'{document["document_id"]} | {document["document_type"].title()}')
                                st.caption(document["source_name"])
                            with head_col2:
                                st.metric("Confidence", f'{document["confidence"]:.2f}')

                            structured_data = document.get("structured_data", {})
                            if structured_data:
                                st.write("Structured data")
                                st.json(structured_data)

                            contract_fields = structured_data.get("contract_fields", {})
                            obligations = contract_fields.get("key_obligations", [])
                            if obligations:
                                st.write("Key obligations")
                                for obligation in obligations:
                                    st.markdown(
                                        f"- {obligation['value']} (`confidence: {obligation['confidence']:.2f}`)"
                                    )

                            field_rows = [
                                {
                                    "Field": field["name"],
                                    "Value": field["value"],
                                    "Confidence": field["confidence"],
                                }
                                for field in document["fields"]
                                if field["name"] != "key_obligations"
                            ]
                            if field_rows:
                                st.write("Extracted fields")
                                st.dataframe(
                                    pd.DataFrame(field_rows),
                                    use_container_width=True,
                                    hide_index=True,
                                )

                            st.caption(document["raw_text_preview"])

                with raw_tab:
                    st.json(result)

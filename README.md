# Document Intelligence System

Mini project MVP for processing 1-3 business documents (invoice, receipt, contract) with:

- Document classification
- Structured data extraction
- Cross-document mismatch detection
- Natural language summary generation

## Tech stack

- Backend: FastAPI + Python
- LLM: OpenAI API
- Frontend: Streamlit

## Project structure

```text
document-intelligence-system/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── routes/
│   │   └── process.py
│   ├── schemas/
│   │   └── document.py
│   ├── services/
│   │   ├── document_service.py
│   │   ├── openai_service.py
│   │   ├── pipeline_service.py
│   │   ├── prompt_service.py
│   │   ├── summary_service.py
│   │   └── validation_service.py
│   └── utils/
│       ├── file_utils.py
│       └── json_utils.py
├── frontend/
│   └── streamlit_app.py
├── requirements.txt
├── .env.example
└── README.md
```

## Setup

1. Create and activate a virtual environment.

```powershell
python -m venv .venv
.venv\Scripts\activate
```

2. Install dependencies.

```powershell
pip install -r requirements.txt
```

3. Create `.env` from `.env.example` and set your OpenAI API key.

## Run the backend

```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Run the frontend

In a second terminal:

```powershell
streamlit run frontend/streamlit_app.py
```

## How it works

1. User provides 1-3 documents by text and/or file upload.
2. FastAPI normalizes all documents into text.
3. OpenAI classifies each document and extracts structured fields into valid JSON.
4. Python validation checks mismatches across amounts, dates, and companies.
5. OpenAI generates a concise summary from extracted data and issues.

## API response shape

```json
{
  "documents": [
    {
      "document_id": "doc_1",
      "source_name": "invoice.txt",
      "document_type": "invoice",
      "confidence": 0.97,
      "fields": [
        {
          "name": "amount",
          "value": "1200.00",
          "confidence": 0.95
        }
      ],
      "raw_text_preview": "..."
    }
  ],
  "issues": [
    {
      "issue_type": "amount_mismatch",
      "severity": "high",
      "message": "Amounts differ across documents.",
      "documents": ["doc_1", "doc_2"]
    }
  ],
  "summary": "..."
}
```

## Notes

- JSON output is validated with Pydantic.
- Structured extraction uses JSON schema plus retry.
- PDF support is optional and handled through local text extraction with `pypdf`.
- The pipeline is modular so prompts, validation rules, and orchestration stay separated.

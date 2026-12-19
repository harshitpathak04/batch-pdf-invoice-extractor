# Batch PDF Invoice Extractor (Python + Gemini + Pydantic + n8n)

Automated batch invoice-processing pipeline that reads raw PDF invoices directly with Gemini, enforces a strict Pydantic schema, tracks processed files via local checkpointing, logs every invoice to Google Sheets, and triggers instant Telegram approval alerts for high-value expenses.

## Architecture

    invoices/ (*.pdf)
            │  Raw PDF bytes + retry loop (max_retries=3)
            ▼
    Python (Gemini Multimodal API + Pydantic Schema)
            │  Skips files logged in processed_invoices.txt
            │  Structured JSON via HTTP POST
            ▼
    n8n Production Webhook
       ├──► Google Sheets (Logs all invoices)
       └──► requires_approval == True (total_amount >= 1000) ──► Telegram Approval Alert

## Key Features

* **Direct Multimodal PDF Parsing:** Feeds raw PDF bytes into `gemini-3.5-flash-lite` via `google-genai` (`types.Part.from_bytes`) with no fragile OCR dependencies.
* **Strict Schema Validation:** Enforces typed fields (`vendor_name`, `invoice_number`, `invoice_date`, `due_date`, `currency`, `subtotal`, `tax_amount`, `total_amount`, `requires_approval`) and a constrained `Literal` category (`Cloud/IT`, `Logistics`, `Software`, `Marketing`, `Operations`, `Other`) using Pydantic `BaseModel`.
* **Resilient Batch Checkpointing:** Wraps extraction in retry logic (`max_retries=3`) and records completed filenames in `processed_invoices.txt` (gitignored) so interrupted runs resume cleanly without reprocessing or duplicating rows.
* **Threshold-Based Approval Routing:** Logs every invoice automatically while routing invoices with `total_amount >= 1000` to an HTML-safe Telegram alert.
* **Environment-Based Config:** Keeps `GEMINI_API_KEY` and `N8N_WEBHOOK_URL` outside source control via `.env`.

## Quick Start

Requires **Python 3.10+**. Copy `.env.example` to `.env`, fill in your `GEMINI_API_KEY` and `N8N_WEBHOOK_URL`, create an `invoices/` folder containing your PDFs, then install dependencies and run:

    pip install -r requirements.txt
    python invoice_extractor.py
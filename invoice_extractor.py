import os
import json
import time
import requests
from pathlib import Path
from typing import Literal
from dotenv import load_dotenv
from pydantic import BaseModel
from google import genai
from google.genai import types

# 1. Load API key
load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
WEBHOOK_URL = os.getenv("N8N_WEBHOOK_URL", "http://localhost:5678/webhook/invoice-tracker")
# 2. Strict Pydantic schema for invoice data
class InvoiceData(BaseModel):
    vendor_name: str
    invoice_number: str
    invoice_date: str
    due_date: str
    currency: str
    subtotal: float
    tax_amount: float
    total_amount: float
    category: Literal["Cloud/IT", "Logistics", "Software", "Marketing", "Operations", "Other"]
    requires_approval: bool  # True if total_amount >= 1000

def extract_invoice(pdf_path: Path, max_retries: int = 3) -> dict | None:
    try:
        pdf_bytes = pdf_path.read_bytes()

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[
                types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"),
                "Extract all structured fields from this invoice PDF accurately.",
            ],
            config=types.GenerateContentConfig(
                system_instruction=(
                    "You are an accounting automation assistant. Extract exact invoice figures. "
                    "Set requires_approval to True if total_amount is 1000 or greater, otherwise False."
                ),
                temperature=0.1,
                response_mime_type="application/json",
                response_schema=InvoiceData,
            ),
        )

        invoice = response.parsed
        data = invoice.model_dump()
        data["source_file"] = pdf_path.name
        return data
    except Exception as e:
        print(f"Failed to process {pdf_path.name}: {e}")
        return None

if __name__ == "__main__":
    invoices_dir = Path("invoices")
    log_file = Path("processed_invoices.txt")

    # 1. Load already-processed filenames so restarts never create duplicates
    processed = set(log_file.read_text().splitlines()) if log_file.exists() else set()
    pdf_files = [p for p in sorted(invoices_dir.glob("*.pdf")) if p.name not in processed]

    print(f"Found {len(pdf_files)} new PDFs to process ({len(processed)} already done).")

    results = []
    for i, pdf_file in enumerate(pdf_files, start=1):
        print(f"[{i}/{len(pdf_files)}] Reading: {pdf_file.name}...")
        extracted = extract_invoice(pdf_file)
        if extracted:
            results.append(extracted)
            print(
                f"  -> {extracted['vendor_name']} | #{extracted['invoice_number']} | "
                f"Total: {extracted['currency']} {extracted['total_amount']} | "
                f"Approval Needed: {extracted['requires_approval']}"
            )
            try:
                res = requests.post(WEBHOOK_URL, json=extracted, timeout=15)
                res.raise_for_status()
                print("  -> Sent to n8n!")
                # 2. Save checkpoint immediately after n8n confirms receipt
                with open(log_file, "a") as lf:
                    lf.write(pdf_file.name + "\n")
            except requests.exceptions.RequestException as e:
                print(f"  -> Failed to send to n8n: {e}")

        # 3. Pace requests (~12-15/min) to stay safely under Gemini, Sheets & Telegram limits
        time.sleep(4)

    with open("extracted_invoices.json", "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nBatch finished! Newly processed: {len(results)} invoices.")
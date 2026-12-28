import json
import logging
from google.genai import Client
from pydantic import BaseModel

GENAI_AVAILABLE = True

class ReceiptItem(BaseModel):
    """Schema for structured document data mapping to your PO columns."""
    qty: str
    revision: str = ""
    part_number: str
    description: str
    unit_price: str
    line_total: str

class POLogData(BaseModel):
    """Schema for summary PO log data."""
    supplier: str
    description: str
    cost: str
    payment_method: str

class DocClassification(BaseModel):
    """Schema for document classification."""
    document_type: str  # e.g., 'invoice', 'receipt', 'packing slip', 'quote', 'other'

class ReceiptParserLLM:
    """Handles AI-based document scraping using Gemini 3 Preview."""
    def __init__(self, api_key: str):
        if not api_key:
            raise ValueError("Gemini API Key is missing from config.json")
        
        self.client = Client(api_key=api_key)
        # Using the Preview ID as required for Gemini 3 in early 2026
        self.model_id = "gemini-3-flash-preview"

    def parse_image(self, pil_image, doc_type="receipt") -> list:
        """Sends image to Gemini; returns a guaranteed JSON list of items."""
        prompt = f"""
        Extract all itemized purchases/line items from this {doc_type}. 
        Ignore taxes and totals.
        For 'description', start with a descriptive noun (e.g., 'SCREW', 'BRACKET').
        Look specifically for 'REV' or 'Revision' numbers for the 'revision' field.
        """
        
        try:
            response = self.client.models.generate_content(
                model=self.model_id,
                contents=[prompt, pil_image],
                config={
                    'response_mime_type': 'application/json',
                    'response_schema': list[ReceiptItem]
                }
            )
            
            if response.parsed:
                # Convert Pydantic objects to dictionaries for the UI
                return [item.model_dump() for item in response.parsed]
            return []
            
        except Exception as e:
            logging.error(f"AI Parsing failed: {e}")
            raise Exception(f"AI could not parse the {doc_type}. Error: {str(e)}")

    def classify_document(self, pil_image) -> str:
        """Classifies the document as invoice, receipt, packing slip, or other."""
        prompt = """
        Analyze this document and determine its primary purpose. 
        Classify it into one of the following exact categories: 'invoice', 'receipt', 'packing slip', 'quote', 'order confirmation', or 'other'.
        """
        
        try:
            response = self.client.models.generate_content(
                model=self.model_id,
                contents=[prompt, pil_image],
                config={
                    'response_mime_type': 'application/json',
                    'response_schema': DocClassification
                }
            )
            
            if response.parsed:
                return response.parsed.document_type.lower()
            return "other"
            
        except Exception as e:
            logging.error(f"AI Classification failed: {e}")
            return "document"

    def parse_po_log_data(self, pil_image, doc_type="receipt") -> dict:
        """Sends image to Gemini; returns summary PO log data."""
        prompt = f"""
        Extract the following summary information from this {doc_type} to log a purchase order:
        1. 'supplier': The vendor or company name (e.g. McMaster, Amazon, DigiKey).
        2. 'description': A single one-line summary of the overall order (e.g., 'plastic material for machining', 'office supplies'). Do NOT list individual line items.
        3. 'cost': The final total cost, including shipping and taxes. Include the currency symbol (e.g. '$123.45').
        4. 'payment_method': The payment method used (e.g., 'CC', 'Credit Card', 'Invoice', 'Account'). Leave empty if not found.
        """
        
        try:
            response = self.client.models.generate_content(
                model=self.model_id,
                contents=[prompt, pil_image],
                config={
                    'response_mime_type': 'application/json',
                    'response_schema': POLogData
                }
            )
            
            if response.parsed:
                return response.parsed.model_dump()
            return {}
            
        except Exception as e:
            logging.error(f"AI Parsing failed for PO Log Data: {e}")
            raise Exception(f"AI could not extract PO log data. Error: {str(e)}")
from llm_api import ReceiptParserLLM
import json

try:
    with open('PurchasePig_Deployment/config.json', 'r') as f:
        import re
        content = re.sub(r'//.*', '', f.read())
        cfg = json.loads(content)
        
    parser = ReceiptParserLLM(cfg['gemini_api_key'])
    print("API Key loaded successfully.")
except Exception as e:
    print(f"Error: {e}")

from google_api import GoogleAPIModel
import json, re

api = GoogleAPIModel()
with open('PurchasePig_Deployment/config.json', 'r') as f:
    content = f.read()
    content = re.sub(r'//.*', '', content)
    cfg = json.loads(content)

rows = api.get_values(cfg['document_id'], f"'{cfg['tab_name_log']}'!A1:L")
print(f"Total rows: {len(rows)}")
for i, row in enumerate(rows):
    if len(row) > 2 and row[2] in ["4215", "4216", "4217", "4218"]:
        print(f"Row {i+1}: {row}")

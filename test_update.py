import json, re, time
from google_api import GoogleAPIModel

api = GoogleAPIModel()
with open('PurchasePig_Deployment/config.json', 'r') as f:
    content = f.read()
    content = re.sub(r'//.*', '', content)
    cfg = json.loads(content)

range_name = f"'{cfg['tab_name_log']}'!A2359:L2359"
row_data = ['12/15/2026', 'TEST', '4215', 'R AND D', 'Mouser Electronics', '', 'Electronic components UPDATE', '$36.63', 'KA', 'N/A', '', '']

print(f"Updating {range_name}...")
api.update_row(cfg['document_id'], range_name, row_data)

print("Fetching immediately...")
rows = api.get_values(cfg['document_id'], range_name)
print(f"Result: {rows}")

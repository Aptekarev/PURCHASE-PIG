import json, re, time
from google_api import GoogleAPIModel

api = GoogleAPIModel()
with open('PurchasePig_Deployment/config.json', 'r') as f:
    content = f.read()
    content = re.sub(r'//.*', '', content)
    cfg = json.loads(content)

range_name = f"'{cfg['tab_name_log']}'!A2360:L2360"
row_data = ['2026-12-15', 'TEST', '4216', 'R AND D', 'DigiKey', '', 'My Test Description', '$100.00', 'KA', 'CC', '', '']

print(f"Updating {range_name}...")
api.update_row(cfg['document_id'], range_name, row_data)
print("Updated.")

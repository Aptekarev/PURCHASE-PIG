import json, re
from google_api import GoogleAPIModel

api = GoogleAPIModel()
with open('PurchasePig_Deployment/config.json', 'r') as f:
    content = f.read()
    content = re.sub(r'//.*', '', content)
    cfg = json.loads(content)

rows = api.get_values(cfg['document_id'], f"'{cfg['tab_name_log']}'!A2359:L2362")
for row in rows:
    print(row)

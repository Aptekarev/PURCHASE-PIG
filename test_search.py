import json, re
from google_api import GoogleAPIModel

api = GoogleAPIModel()
res = api.search_drive_file(query="trashed=false", target_prefix=f"PO - 4215")
print(f"Type of res: {type(res)}")
print(f"Res: {res}")

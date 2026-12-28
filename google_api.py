import os
import time
import logging
import threading
from typing import List, Dict, Any, Optional, Callable
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from config import BASE_DIR

SCOPES = [
    'https://www.googleapis.com/auth/spreadsheets',
    'https://www.googleapis.com/auth/drive'
]

# --- Thread-Local Storage to prevent SSL socket collisions ---
thread_local = threading.local()

def retry_network(max_attempts: int = 3, base_delay: float = 1.0) -> Callable:
    """Automatically retries a failing network request before throwing an error."""
    def decorator(func: Callable) -> Callable:
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            for attempt in range(max_attempts):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    logging.warning(f"Network error in {func.__name__} (Attempt {attempt+1}/{max_attempts}): {e}")
                    if attempt == max_attempts - 1:
                        raise e
                    time.sleep(base_delay * (2 ** attempt)) # Waits 1s, 2s, 4s...
        return wrapper
    return decorator


class GoogleAPIModel:
    """Decoupled Model for all Google Cloud Operations."""
    def __init__(self) -> None:
        self.token_path = os.path.join(BASE_DIR, 'token.json')
        self.creds_path = os.path.join(BASE_DIR, 'credentials.json')
        self.authenticate() # Ensure token is generated/valid on main thread first

    def authenticate(self) -> None:
        creds = None
        if os.path.exists(self.token_path):
            creds = Credentials.from_authorized_user_file(self.token_path, SCOPES)
        
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not os.path.exists(self.creds_path):
                    raise FileNotFoundError(f"Missing {self.creds_path}. Please download it from Google Cloud Console.")
                flow = InstalledAppFlow.from_client_secrets_file(self.creds_path, SCOPES)
                creds = flow.run_local_server(port=0)
            with open(self.token_path, 'w') as token:
                token.write(creds.to_json())

    @property
    def sheets_service(self):
        """Creates a unique Google Sheets connection for the current thread."""
        if not hasattr(thread_local, 'sheets'):
            creds = Credentials.from_authorized_user_file(self.token_path, SCOPES)
            thread_local.sheets = build('sheets', 'v4', credentials=creds, cache_discovery=False)
        return thread_local.sheets

    @property
    def drive_service(self):
        """Creates a unique Google Drive connection for the current thread."""
        if not hasattr(thread_local, 'drive'):
            creds = Credentials.from_authorized_user_file(self.token_path, SCOPES)
            thread_local.drive = build('drive', 'v3', credentials=creds, cache_discovery=False)
        return thread_local.drive

    @retry_network(max_attempts=3)
    def get_values(self, spreadsheet_id: str, range_name: str) -> List[List[Any]]:
        result = self.sheets_service.spreadsheets().values().get(
            spreadsheetId=spreadsheet_id, range=range_name).execute()
        return result.get('values', [])

    @retry_network(max_attempts=3)
    def batch_get(self, spreadsheet_id: str, ranges: List[str]) -> List[Any]:
        result = self.sheets_service.spreadsheets().values().batchGet(
            spreadsheetId=spreadsheet_id, ranges=ranges).execute()
        return result.get('valueRanges', [])

    @retry_network(max_attempts=3)
    def append_row(self, spreadsheet_id: str, range_name: str, values: List[Any]) -> None:
        body = {"values": [values]}
        self.sheets_service.spreadsheets().values().append(
            spreadsheetId=spreadsheet_id, range=range_name,
            valueInputOption="USER_ENTERED", insertDataOption="INSERT_ROWS", body=body).execute()

    @retry_network(max_attempts=3)
    def update_row(self, spreadsheet_id: str, range_name: str, values: List[Any]) -> None:
        body = {"values": [values]}
        self.sheets_service.spreadsheets().values().update(
            spreadsheetId=spreadsheet_id, range=range_name,
            valueInputOption="USER_ENTERED", body=body).execute()

    @retry_network(max_attempts=3)
    def batch_update(self, spreadsheet_id: str, updates: List[Dict[str, Any]]) -> None:
        batch_data = [{'range': u['range'], 'majorDimension': 'ROWS', 'values': u['values']} for u in updates]
        self.sheets_service.spreadsheets().values().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={'valueInputOption': 'USER_ENTERED', 'data': batch_data}
        ).execute()

    @retry_network(max_attempts=3)
    def search_drive_file(self, query: str, target_prefix: str) -> Optional[Dict[str, Any]]:
        results = self.drive_service.files().list(
            q=query, pageSize=10, orderBy="modifiedTime desc", 
            fields="files(id, name, webViewLink)").execute()
        for f in results.get('files', []):
            name = f.get('name', '')
            if name.startswith(target_prefix) or f", {target_prefix}" in name:
                return f
        return None

    @retry_network(max_attempts=3)
    def copy_file(self, template_id: str, new_name: str) -> Dict[str, Any]:
        file_metadata = {'name': new_name}
        return self.drive_service.files().copy(fileId=template_id, body=file_metadata).execute()

    @retry_network(max_attempts=2)
    def get_user_email(self) -> str:
        try:
            about = self.drive_service.about().get(fields="user").execute()
            return about['user']['emailAddress']
        except Exception:
            return ""
            
    @retry_network(max_attempts=3)
    def get_sheet_meta(self, spreadsheet_id: str, tab_name: str) -> int:
        meta = self.sheets_service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
        for sheet in meta.get('sheets', []):
            if sheet['properties']['title'] == tab_name:
                return sheet['properties']['sheetId']
        raise ValueError(f"Tab '{tab_name}' not found.")
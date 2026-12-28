"""
PURCHASE PIG
REVISION = 1.1
Release notes (1.1): Added "payment method" to file names.
Description: Configuration manager for handling application settings, 
file paths, and directory initialization. IF CHANGED, DELETE CONFIG.JSON 
"""

import os
import sys
import json
import logging
from dataclasses import dataclass, asdict
from typing import Dict, Any

# Dynamic path logic for PyInstaller
if getattr(sys, 'frozen', False):
    # This is the temporary folder where PyInstaller extracts bundled images
    INTERNAL_ASSET_DIR = sys._MEIPASS
    # This remains the folder where the .exe actually sits (for config/tokens/logs)
    BASE_DIR = os.path.dirname(sys.executable)
else:
    INTERNAL_ASSET_DIR = os.path.dirname(os.path.abspath(__file__))
    BASE_DIR = INTERNAL_ASSET_DIR

CONFIG_PATH = os.path.join(BASE_DIR, 'config.json')

@dataclass
class AppSettings:
    document_id: str = ""
    po_template_id: str = ""
    receiving_sheet_id: str = ""
    
    folder_po_save: str = "C:\\Users\\user25\\Cito Medical Dropbox\\Kenny Aptekarev\\Python Test Scripts\\PURCHASE PIG\\POs"
    folder_estimates: str = "C:\\Users\\user25\\Cito Medical Dropbox\\Kenny Aptekarev\\Python Test Scripts\\PURCHASE PIG\\ESTIMATES"
    folder_receipts: str = "C:\\Users\\user25\\Cito Medical Dropbox\\Kenny Aptekarev\\Python Test Scripts\\PURCHASE PIG\\RECEIPTS"
    folder_packing: str = "C:\\Users\\user25\\Cito Medical Dropbox\\Kenny Aptekarev\\Python Test Scripts\\PURCHASE PIG\\PACKING SLIPS"
    
    file_debug_log: str = "app_debug.log"
    file_icon_undo_redo: str = "UNDO-REDO ICON.png"
    
    gemini_api_key: str = ""
    github_repo: str = ""

class ConfigManager:
    def __init__(self) -> None:
        self.settings = AppSettings()
        self.load_config()
        self.setup_directories()

    def load_config(self) -> None:
        if not os.path.exists(CONFIG_PATH):
            self.save_config()
            return
        try:
            with open(CONFIG_PATH, 'r') as f:
                raw = f.read()
            cleaned = "\n".join(
                line.split(" //", 1)[0] if " //" in line else line
                for line in raw.splitlines()
            )
            data: Dict[str, Any] = json.loads(cleaned)
            for key, value in data.items():
                if hasattr(self.settings, key):
                    setattr(self.settings, key, value)
        except Exception as e:
            logging.error(f"Failed to load config: {e}")

    def save_config(self) -> None:
        try:
            with open(CONFIG_PATH, 'w') as f:
                json.dump(asdict(self.settings), f, indent=4)
        except Exception as e:
            logging.error(f"Failed to save config: {e}")

    def setup_directories(self) -> None:
        # User folders stay relative to the .exe location, UNLESS an absolute path is provided in config
        self.po_folder = os.path.join(BASE_DIR, self.settings.folder_po_save)
        self.estimate_folder = os.path.join(BASE_DIR, self.settings.folder_estimates)
        self.receipt_folder = os.path.join(BASE_DIR, self.settings.folder_receipts)
        self.packing_folder = os.path.join(BASE_DIR, self.settings.folder_packing)
        
        # BUNDLED ASSETS
        self.icon_path = os.path.join(INTERNAL_ASSET_DIR, self.settings.file_icon_undo_redo)
        self.logo_path = os.path.join(INTERNAL_ASSET_DIR, "Cito_White.jpg")
        
        # Create user folders if they don't exist
        for folder in [self.po_folder, self.estimate_folder, self.receipt_folder, self.packing_folder]:
            os.makedirs(folder, exist_ok=True)
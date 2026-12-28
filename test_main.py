import unittest
from unittest.mock import patch, MagicMock
import tkinter as tk

# Safely import TkinterDnD for the test environment
try: 
    from tkinterdnd2 import TkinterDnD
    DND_AVAILABLE = True
except ImportError: 
    DND_AVAILABLE = False

# Import your application class
from main import PurchaseLoggerGUI

class TestPurchaseLoggerGUI(unittest.TestCase):
    
    @classmethod
    def setUpClass(cls):
        """Create the main Tkinter window ONCE for all tests."""
        # Fix: Use TkinterDnD.Tk() if the library is available, otherwise fallback.
        if DND_AVAILABLE:
            cls.root = TkinterDnD.Tk()
        else:
            cls.root = tk.Tk()

    @classmethod
    def tearDownClass(cls):
        """Destroy the Tkinter window after all tests finish."""
        if cls.root:
            cls.root.destroy()

    @patch('main.GoogleAPIModel')
    @patch('main.ConfigManager')
    def setUp(self, MockConfigManager, MockGoogleAPIModel):
        """Runs before each test."""
        # 1. Setup Mock Configuration
        mock_cm = MagicMock()
        mock_cm.settings.document_id = "mock_doc_id"
        mock_cm.settings.po_template_id = "mock_po_id"
        mock_cm.settings.receiving_sheet_id = "mock_recv_id"
        mock_cm.settings.tab_name_log = "LOG"
        mock_cm.settings.tab_name_supplier = "SUPPLIER"
        mock_cm.settings.tab_name_receiving = "RECEIVING"
        mock_cm.folder_po_save = "mock_POs"
        mock_cm.folder_receipts = "mock_RECEIPTS"
        mock_cm.folder_packing = "mock_PACKING"
        mock_cm.settings.gemini_api_key = "mock_key"
        MockConfigManager.return_value = mock_cm
        
        # 2. Instantiate Application using the shared root
        self.app = PurchaseLoggerGUI(self.root)
        
        # 3. Force Tkinter to process all pending events to render UI
        self.root.update()

    def tearDown(self):
        """Runs after each test to clean up."""
        self.app.is_running = False
        if self.app.task_queue:
            self.app.task_queue.put(None) # Unblock worker thread
            
        # Destroy all widgets so the next test gets a clean window
        for widget in self.root.winfo_children():
            widget.destroy()

    def test_gui_initialization(self):
        """Test that the main layout frames and variables are created."""
        self.assertIsNotNone(self.app.top_frame)
        self.assertIsNotNone(self.app.bottom_frame)
        
        # Verify the 4 main panels exist
        self.assertIsNotNone(self.app.box_log)
        self.assertIsNotNone(self.app.box_po)
        self.assertIsNotNone(self.app.box_receipt)
        self.assertIsNotNone(self.app.box_packing)
        
        # Verify the status variable starts properly
        self.assertEqual(self.app.status_var.get(), "Authenticating Google API...")

    def test_clear_form_logic(self):
        """Test that the clear_form method successfully wipes user inputs."""
        # 1. Inject some dummy data into the UI widgets
        self.app.box_search_id.insert(0, "PO-1234")
        self.app.box_code.set("PROJECT-X")
        self.app.box_desc.insert(0, "Test hardware supplies")
        self.app.box_cost.insert(0, "150.00")
        
        # Verify data is there
        self.assertEqual(self.app.box_search_id.get(), "PO-1234")
        self.assertEqual(self.app.box_code.get(), "PROJECT-X")
        
        # 2. Trigger the clear form method
        self.app.clear_form()
        
        # 3. Assert all fields are empty
        self.assertEqual(self.app.box_search_id.get(), "")
        self.assertEqual(self.app.box_code.get(), "")
        self.assertEqual(self.app.box_desc.get(), "")
        self.assertEqual(self.app.box_cost.get(), "")
        self.assertIsNone(self.app.editing_row_index)

if __name__ == '__main__':
    unittest.main()
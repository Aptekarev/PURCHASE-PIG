import unittest
from unittest.mock import patch, MagicMock
from datetime import datetime
import tkinter as tk

# Safely import TkinterDnD for the test environment
try: 
    from tkinterdnd2 import TkinterDnD
    DND_AVAILABLE = True
except ImportError: 
    DND_AVAILABLE = False

from main import PurchaseLoggerGUI

class TestBaseLayer(unittest.TestCase):
    
    @classmethod
    def setUpClass(cls):
        """Create the main Tkinter window ONCE to avoid UI teardown errors."""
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
        """Runs before each test to guarantee a fresh application state."""
        mock_cm = MagicMock()
        MockConfigManager.return_value = mock_cm
        
        self.app = PurchaseLoggerGUI(self.root)
        self.root.update()

    def tearDown(self):
        """Runs after each test to unblock threads and clear the UI."""
        self.app.is_running = False
        if self.app.task_queue:
            self.app.task_queue.put(None)
            
        for widget in self.root.winfo_children():
            widget.destroy()

    # =========================================================
    # UNIT TESTS: The Base Layer
    # =========================================================

    def test_sanitize_filename(self):
        """Test that illegal Windows filename characters are stripped out."""
        # Provide a string packed with characters that Windows blocks in filenames
        dirty_name = 'My:Receipt/For*Supplies?|<>.pdf'
        expected_clean_name = 'MyReceiptForSupplies.pdf'
        
        # Execute the function
        result = self.app.sanitize_filename(dirty_name)
        
        # Assert the function successfully stripped the bad characters
        self.assertEqual(result, expected_clean_name)

    @patch('main.datetime')
    def test_build_new_filename(self, mock_datetime):
        """Test that the app accurately constructs file names from UI inputs."""
        mock_datetime.now.return_value = datetime(2026, 10, 14)
        # 1. Inject test data directly into the UI widgets
        self.app.box_search_id.insert(0, "1055")
        self.app.box_code.set("PRJ-ALPHA")
        self.app.box_supplier.set("McMaster-Carr")
        self.app.box_req.set("Kenny")
        self.app.box_pay.set("Credit Card")
        self.app.box_cost.insert(0, "450.00")

        # Format: "{YYYY.MM.DD}, {prefix}, {payment}, PO - {id}, {code}, {supplier}, {req}, {cost}{ext}"
        result = self.app.build_new_filename("RECEIPT", ".pdf")
        expected_name = "2026.10.14, RECEIPT, CC, PO - 1055, PRJ-ALPHA, McMaster-Carr, Kenny, $450.00.pdf"
        self.assertEqual(result, expected_name)

        estimate_name = self.app.build_new_filename("ESTIMATE", ".pdf")
        self.assertEqual(estimate_name, "2026.10.14, ESTIMATE, CC, PO - 1055, PRJ-ALPHA, McMaster-Carr, Kenny, $450.00.pdf")

        packing_name = self.app.build_new_filename("PACKING SLIP", ".jpg")
        self.assertEqual(packing_name, "2026.10.14, PACKING SLIP, CC, PO - 1055, PRJ-ALPHA, McMaster-Carr, Kenny, $450.00.jpg")

        po_name = self.app.build_new_filename("PO", "")
        self.assertEqual(po_name, "2026.10.14, PO, CC, PO - 1055, PRJ-ALPHA, McMaster-Carr, Kenny, $450.00")

        doc_name = self.app.build_new_filename("RECEIPT", ".pdf", doc=2)
        self.assertEqual(doc_name, "2026.10.14, RECEIPT, CC, PO - 1055, PRJ-ALPHA, McMaster-Carr, Kenny, $450.00, DOC 2.pdf")

    def test_get_cleaned_suggestions(self):
        """
        Test the data cleaning algorithm that populates your dropdown boxes.
        It should remove duplicates, ignore empty strings, and enforce capitalization.
        """
        raw_api_data = [
            "Apple",       # Valid
            "apple",       # Invalid (starts with lowercase)
            " Banana ",    # Valid (needs stripping)
            "  Banana",    # Duplicate (should be ignored)
            "cherry",      # Invalid (starts with lowercase)
            "",            # Invalid (empty)
            None           # Invalid (NoneType)
        ]
        
        # Execute the cleaning function
        cleaned_data = self.app._get_cleaned_suggestions(raw_api_data)
        
        # We expect exactly 'Apple' and 'Banana' in alphabetical order
        expected_data = ["Apple", "Banana"]
        
        self.assertEqual(cleaned_data, expected_data)

    def test_get_current_state(self):
        """Test that the app accurately reads and packages all current form data."""
        self.app.box_code.set("R&D-100")
        self.app.box_desc.insert(0, "Test brackets")
        
        state = self.app.get_current_state()
        
        # Verify the dictionary maps the UI state correctly
        self.assertEqual(state['code'], "R&D-100")
        self.assertEqual(state['desc'], "Test brackets")
        self.assertEqual(state['supplier'], "") # Should be empty as we didn't set it

if __name__ == '__main__':
    unittest.main()
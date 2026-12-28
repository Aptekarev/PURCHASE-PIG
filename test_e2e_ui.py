import unittest
from unittest.mock import patch, MagicMock
import tkinter as tk

# Safely import TkinterDnD for the test environment
try: 
    from tkinterdnd2 import TkinterDnD
    DND_AVAILABLE = True
except ImportError: 
    DND_AVAILABLE = False

from main import PurchaseLoggerGUI

class TestEndToEndUI(unittest.TestCase):
    
    @classmethod
    def setUpClass(cls):
        """Create the main Tkinter window ONCE for all tests."""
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
        mock_cm = MagicMock()
        MockConfigManager.return_value = mock_cm
        
        self.app = PurchaseLoggerGUI(self.root)
        self.root.update()

    def tearDown(self):
        """Runs after each test to clean up."""
        self.app.is_running = False
        if self.app.task_queue:
            self.app.task_queue.put(None)
            # FIX: Wait for the background thread to finish before destroying the window!
            if self.app.worker_thread and self.app.worker_thread.is_alive():
                self.app.worker_thread.join(timeout=1.0)
            
        # Stop the progress bar animation so it doesn't crash when destroyed
        self.app.progress.stop()
        self.root.update() # Flush any remaining graphical events
            
        for widget in self.root.winfo_children():
            widget.destroy()

    # =========================================================
    # END-TO-END UI TESTS: Simulating User Interactions
    # =========================================================

    def test_ui_busy_state_locks_buttons(self):
        """
        Simulate the app going into a 'loading' state and verify 
        that critical buttons are disabled so the user can't double-click.
        """
        self.app.toggle_busy_state(busy=True)
        
        self.assertEqual(str(self.app.btn_submit.cget('state')), 'disabled')
        self.assertEqual(str(self.app.btn_search.cget('state')), 'disabled')
        
        self.app.toggle_busy_state(busy=False)
        
        self.assertEqual(str(self.app.btn_submit.cget('state')), 'normal')
        self.assertEqual(str(self.app.btn_search.cget('state')), 'normal')

    def test_clear_button_click_simulation(self):
        """
        Simulate a user typing into the UI, then clicking the "CLEAR/NEW" button.
        """
        self.app.box_search_id.insert(0, "9999")
        self.app.box_desc.insert(0, "Some random text")
        
        self.assertEqual(self.app.box_search_id.get(), "9999")
        
        # Simulate a physical mouse click
        self.app.btn_clear.invoke()
        
        self.assertEqual(self.app.box_search_id.get(), "")
        self.assertEqual(self.app.box_desc.get(), "")
        self.assertEqual(self.app.status_var.get(), "Form cleared.")

    def test_search_button_triggers_status_update(self):
        """
        Simulate a user searching for a PO and verify the UI immediately
        updates the status text before the async API call fires.
        """
        # FIX: Force the UI out of the startup "Authenticating" locked state
        self.app.toggle_busy_state(busy=False)
        self.root.update()
        
        test_po = "777"
        self.app.box_search_id.insert(0, test_po)
        
        # Click the search button
        self.app.btn_search.invoke()
        self.root.update()
        
        # Verify the text changed correctly
        expected_status = f"Pulling PO #{test_po} from Log..."
        self.assertEqual(self.app.status_var.get(), expected_status)

if __name__ == '__main__':
    unittest.main()
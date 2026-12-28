import unittest
from unittest.mock import patch, MagicMock
import os

# Import the modules we are testing
from config import ConfigManager
from google_api import retry_network
from llm_api import ReceiptParserLLM, ReceiptItem

class TestIntegrationLayer(unittest.TestCase):

    # =========================================================
    # INTEGRATION TESTS: File System, Networking, and AI APIs
    # =========================================================

    @patch('os.makedirs')
    @patch('config.ConfigManager.load_config') # Prevent reading the real config.json
    def test_config_directory_setup(self, mock_load, mock_makedirs):
        """
        Test that the ConfigManager successfully attempts to create 
        the necessary local directories (POs, Receipts, Packing Slips).
        """
        # Initialize the manager
        cm = ConfigManager()
        
        # Assert that os.makedirs was called to create our 3 main folders
        self.assertGreaterEqual(mock_makedirs.call_count, 3)
        
        # Extract the arguments passed to os.makedirs to verify the folder names
        created_paths = [call[0][0] for call in mock_makedirs.call_args_list]
        
        # Check that our configured folder names exist somewhere in the created paths
        self.assertTrue(any(cm.settings.folder_po_save in path for path in created_paths))
        self.assertTrue(any(cm.settings.folder_receipts in path for path in created_paths))
        self.assertTrue(any(cm.settings.folder_packing in path for path in created_paths))

    @patch('time.sleep') # Patch sleep so our test doesn't actually wait 3 seconds!
    def test_retry_network_decorator(self, mock_sleep):
        """
        Test the Google API @retry_network decorator.
        We will force a function to fail twice and succeed on the third try 
        to ensure the backoff logic works perfectly.
        """
        # Create a mock function that raises an Exception twice, then returns "Success"
        mock_api_call = MagicMock(side_effect=[Exception("Network Flake 1"), Exception("Network Flake 2"), "Success"])
        
        # FIX: Give the mock a __name__ so your logging function doesn't crash!
        mock_api_call.__name__ = "mock_api_call"
        
        # Manually apply your decorator to our fake function
        decorated_function = retry_network(max_attempts=3, base_delay=1.0)(mock_api_call)
        
        # Execute it
        result = decorated_function()
        
        # Assertions
        self.assertEqual(result, "Success", "The function should eventually return the successful result.")
        self.assertEqual(mock_api_call.call_count, 3, "The API call should have been attempted exactly 3 times.")
        self.assertEqual(mock_sleep.call_count, 2, "The system should have paused twice between the 3 attempts.")

    @patch('llm_api.Client')
    def test_gemini_receipt_parsing(self, MockGeminiClient):
        """
        Test that the AI Receipt Parser properly formats the response 
        into the structured list of dictionaries the GUI expects.
        """
        # 1. Setup the fake Gemini Client and its response
        mock_instance = MockGeminiClient.return_value
        mock_response = MagicMock()
        
        # Create a fake Pydantic object that simulates what Gemini 3 returns
        fake_item = ReceiptItem(
            qty="5",
            revision="REV-B",
            part_number="PN-999",
            description="TITANIUM BRACKET",
            unit_price="12.50",
            line_total="62.50"
        )
        mock_response.parsed = [fake_item]
        mock_instance.models.generate_content.return_value = mock_response
        
        # 2. Initialize your parser class
        parser = ReceiptParserLLM(api_key="fake_test_key_123")
        
        # Dummy image object (we don't need a real image since we mocked the AI)
        dummy_image = MagicMock()
        
        # 3. Call the parsing method
        result = parser.parse_image(dummy_image)
        
        # 4. Assertions to verify the data was transformed correctly for the UI
        mock_instance.models.generate_content.assert_called_once()
        self.assertIsInstance(result, list)
        self.assertEqual(len(result), 1)
        
        # Verify it successfully converted the Pydantic object to a dictionary
        self.assertEqual(result[0]['description'], "TITANIUM BRACKET")
        self.assertEqual(result[0]['qty'], "5")
        self.assertEqual(result[0]['unit_price'], "12.50")

if __name__ == '__main__':
    unittest.main()
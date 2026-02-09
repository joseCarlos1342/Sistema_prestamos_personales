
import unittest
import sys
import os
import json
from unittest.mock import MagicMock, patch

# Add project root to path
sys.path.append(os.getcwd())

from app.utils.helpers import safe_float

class TestSemgrepFixes(unittest.TestCase):

    def test_safe_float(self):
        """Verify safe_float handles NaN, Infinity and valid numbers correctly"""
        # Valid numbers
        self.assertEqual(safe_float(10.5), 10.5)
        self.assertEqual(safe_float("10.5"), 10.5)
        self.assertEqual(safe_float(0), 0.0)
        
        # NaN and Infinity
        self.assertEqual(safe_float(float('nan')), 0.0)
        self.assertEqual(safe_float(float('inf')), 0.0)
        self.assertEqual(safe_float(float('-inf')), 0.0)
        self.assertEqual(safe_float("nan"), 0.0)
        self.assertEqual(safe_float("inf"), 0.0)
        self.assertEqual(safe_float("-inf"), 0.0)
        
        # Invalid inputs
        self.assertEqual(safe_float("not a number"), 0.0)
        self.assertEqual(safe_float(None), 0.0)

    # @patch('app.blueprints.api.logging')
    # @patch('app.blueprints.api.request')
    # @patch('app.blueprints.api.jsonify')
    # @patch('app.blueprints.api.get_loan_repository')
    # def test_api_sync_loan_logging(self, mock_repo, mock_jsonify, mock_request, mock_logging):
    #     pass

if __name__ == '__main__':
    unittest.main()

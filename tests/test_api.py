# tests/test_api.py
import unittest
import json
import os
import sys

# Ensure parent directory is in python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from web_server import app, processor

class TestChildSafetyAPI(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        # Ensure processor has test configurations
        processor.load_config()

    def test_status_endpoint(self):
        """Test the system status GET endpoint"""
        response = self.client.get("/api/status")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("status", data)
        self.assertIn("fps", data)
        self.assertIn("active_tracks", data)

    def test_config_endpoint(self):
        """Test the configuration GET endpoint"""
        response = self.client.get("/api/config")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("email_alerts", data)
        self.assertIn("audio_alerts", data)
        self.assertIn("video_source", data)

    def test_roi_endpoint(self):
        """Test the ROI polygon coordinates getter"""
        response = self.client.get("/api/roi")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("pool_polygon", data)

    def test_videos_endpoint(self):
        """Test listing local test videos"""
        response = self.client.get("/api/videos")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("videos", data)
        self.setIsInstance(data["videos"], list)

    def test_alerts_endpoint(self):
        """Test fetching alert history items"""
        response = self.client.get("/api/alerts")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.setIsInstance(data, list)
        if len(data) > 0:
            item = data[0]
            self.assertIn("filename", item)
            self.assertIn("person_id", item)
            self.assertIn("level", item)
            self.assertIn("risk_score", item)

    def setIsInstance(self, val, t):
        self.assertTrue(isinstance(val, t))

if __name__ == "__main__":
    unittest.main()

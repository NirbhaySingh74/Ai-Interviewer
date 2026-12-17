"""Streamlit frontend integration tests with no network calls."""
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


class StreamlitPages(unittest.TestCase):
    def test_home(self):
        page = AppTest.from_file("streamlit_app.py").run(timeout=15)
        self.assertFalse(page.exception)
        document = page.session_state["document"]
        self.assertEqual(document["page"], "/")
        self.assertIn("Try Demo", document["html"])
        self.assertIn("<style>", document["html"])
        self.assertNotIn('href="/static/', document["html"])

    @patch("app.generate", side_effect=AssertionError("Unexpected generation"))
    def test_navigation(self, generate):
        page = AppTest.from_file("streamlit_app.py").run(timeout=15)
        self.assertFalse(page.exception)
        self.assertEqual(page.session_state["page_id"], "home")
        page.run()
        self.assertEqual(page.session_state["document"]["page"], "/")
        generate.assert_not_called()

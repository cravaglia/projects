"""
Tests for the NiCE Feedback Management Help Agent.
"""

import json
import unittest
from unittest.mock import MagicMock, patch

import app as agent_app


class TestChatEndpoint(unittest.TestCase):

    def setUp(self):
        agent_app.app.config["TESTING"] = True
        self.client = agent_app.app.test_client()

    # ── Input validation ─────────────────────────────────────────────

    def test_missing_message_returns_400(self):
        res = self.client.post(
            "/chat",
            data=json.dumps({}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)
        body = res.get_json()
        self.assertIn("error", body)

    def test_empty_message_returns_400(self):
        res = self.client.post(
            "/chat",
            data=json.dumps({"message": "   "}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)

    def test_non_string_message_returns_400(self):
        res = self.client.post(
            "/chat",
            data=json.dumps({"message": 42}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 400)

    # ── Successful chat call ─────────────────────────────────────────

    def _mock_openai_response(self, text):
        """Return a mock object that looks like an OpenAI chat completion."""
        choice = MagicMock()
        choice.message.content = text
        response = MagicMock()
        response.choices = [choice]
        return response

    @patch("app.get_client")
    def test_valid_message_returns_reply(self, mock_get_client):
        expected_reply = (
            "To create a post-call IVR survey, navigate to Surveys in Feedback Management.\n\n"
            "Sources:\n- https://help.nice-incontact.com/content/feedback/deployment/ivrdeployment.htm"
        )
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = self._mock_openai_response(expected_reply)
        mock_get_client.return_value = mock_client

        res = self.client.post(
            "/chat",
            data=json.dumps({"message": "How do I create a post-call IVR survey?"}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body["reply"], expected_reply)

    @patch("app.get_client")
    def test_history_is_passed_to_openai(self, mock_get_client):
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = self._mock_openai_response("Some answer.")
        mock_get_client.return_value = mock_client

        history = [
            {"role": "user", "content": "What is NPS?"},
            {"role": "assistant", "content": "NPS stands for Net Promoter Score."},
        ]

        self.client.post(
            "/chat",
            data=json.dumps({"message": "How is it calculated?", "history": history}),
            content_type="application/json",
        )

        call_args = mock_client.chat.completions.create.call_args
        messages = call_args.kwargs.get("messages") or call_args.args[0]
        # System prompt first, then history, then new user message
        roles = [m["role"] for m in messages]
        self.assertEqual(roles[0], "system")
        self.assertIn("user", roles)
        self.assertIn("assistant", roles)

    @patch("app.get_client")
    def test_invalid_history_entries_are_ignored(self, mock_get_client):
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = self._mock_openai_response("An answer.")
        mock_get_client.return_value = mock_client

        # Mixed valid and invalid history entries
        history = [
            {"role": "user", "content": "Valid question"},
            {"role": "invalid_role", "content": "Should be stripped"},
            "not a dict at all",
            {"role": "assistant"},           # missing content
        ]

        res = self.client.post(
            "/chat",
            data=json.dumps({"message": "Follow-up question", "history": history}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)

    # ── OpenAI API error handling ────────────────────────────────────

    @patch("app.get_client")
    def test_openai_error_returns_502(self, mock_get_client):
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = Exception("Network error")
        mock_get_client.return_value = mock_client

        res = self.client.post(
            "/chat",
            data=json.dumps({"message": "What is CSAT?"}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 502)
        body = res.get_json()
        self.assertIn("error", body)

    # ── Static files ─────────────────────────────────────────────────

    def test_index_returns_200(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"NiCE Feedback Management", res.data)

    # ── System prompt content ────────────────────────────────────────

    def test_system_prompt_contains_key_sections(self):
        from system_prompt import SYSTEM_PROMPT, HELP_SOURCES
        self.assertIn("NiCE Feedback Management", SYSTEM_PROMPT)
        self.assertIn("clarifying question", SYSTEM_PROMPT)
        self.assertIn("Sources:", SYSTEM_PROMPT)
        self.assertIn("I'm sorry, I can't find that information", SYSTEM_PROMPT)
        self.assertGreater(len(HELP_SOURCES), 0)

    def test_help_sources_are_valid_urls(self):
        from system_prompt import HELP_SOURCES
        for key, url in HELP_SOURCES.items():
            with self.subTest(key=key):
                self.assertTrue(url.startswith("https://"), f"{key}: URL should start with https://")


if __name__ == "__main__":
    unittest.main()

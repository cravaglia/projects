"""
Tests for the NiCE Feedback Management Help Agent.
"""

import json
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch, mock_open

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

    def _create_mock_openai_response(self, text):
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
        mock_client.chat.completions.create.return_value = self._create_mock_openai_response(expected_reply)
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
        mock_client.chat.completions.create.return_value = self._create_mock_openai_response("Some answer.")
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
        mock_client.chat.completions.create.return_value = self._create_mock_openai_response("An answer.")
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

    @patch("app.find_relevant_articles")
    @patch("app.get_client")
    def test_retrieved_context_injected_as_system_message(self, mock_get_client, mock_find):
        """When the retriever returns articles, a context system message is added."""
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = self._create_mock_openai_response("Answer.")
        mock_get_client.return_value = mock_client

        mock_find.return_value = [
            {
                "url": "https://help.nice-incontact.com/content/feedback/surveys/surveys.htm",
                "title": "Surveys",
                "content": "Surveys allow you to collect feedback.",
            }
        ]

        self.client.post(
            "/chat",
            data=json.dumps({"message": "Tell me about surveys"}),
            content_type="application/json",
        )

        call_args = mock_client.chat.completions.create.call_args
        messages = call_args.kwargs.get("messages") or call_args.args[0]
        system_messages = [m for m in messages if m["role"] == "system"]
        # There should be at least 2 system messages: base prompt + context block
        self.assertGreaterEqual(len(system_messages), 2)
        context_content = system_messages[1]["content"]
        self.assertIn("Surveys", context_content)
        self.assertIn("help.nice-incontact.com", context_content)

    @patch("app.find_relevant_articles")
    @patch("app.get_client")
    def test_no_context_injected_when_retriever_empty(self, mock_get_client, mock_find):
        """When the retriever returns nothing, only one system message is used."""
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = self._create_mock_openai_response("Answer.")
        mock_get_client.return_value = mock_client
        mock_find.return_value = []

        self.client.post(
            "/chat",
            data=json.dumps({"message": "An obscure question"}),
            content_type="application/json",
        )

        call_args = mock_client.chat.completions.create.call_args
        messages = call_args.kwargs.get("messages") or call_args.args[0]
        system_messages = [m for m in messages if m["role"] == "system"]
        self.assertEqual(len(system_messages), 1)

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


class TestRetriever(unittest.TestCase):
    """Tests for the retriever module."""

    def setUp(self):
        # Reset the retriever's cached articles before each test
        import retriever
        retriever._cached_articles = None

    def _set_articles(self, articles):
        """Set the cached articles in the retriever for test isolation."""
        import retriever
        retriever._cached_articles = articles

    def test_returns_empty_list_when_no_kb(self):
        from retriever import find_relevant_articles
        self._set_articles([])
        result = find_relevant_articles("survey deployment")
        self.assertEqual(result, [])

    def test_returns_relevant_article(self):
        from retriever import find_relevant_articles
        self._set_articles([
            {
                "url": "https://help.nice-incontact.com/content/feedback/surveys/surveys.htm",
                "title": "Surveys Overview",
                "content": "This page describes how to create and manage surveys.",
            },
            {
                "url": "https://help.nice-incontact.com/content/feedback/reports/reports.htm",
                "title": "Reports",
                "content": "Reports allow you to view response data.",
            },
        ])
        # "surveys" and "create" both appear in the first article's content
        results = find_relevant_articles("create surveys", top_n=2)
        self.assertTrue(len(results) >= 1)
        urls = [r["url"] for r in results]
        self.assertIn(
            "https://help.nice-incontact.com/content/feedback/surveys/surveys.htm", urls
        )

    def test_title_match_boosts_score(self):
        from retriever import find_relevant_articles
        self._set_articles([
            {
                "url": "https://help.nice-incontact.com/content/feedback/surveys/surveys.htm",
                "title": "Surveys",
                "content": "General feedback content without the word.",
            },
            {
                "url": "https://help.nice-incontact.com/content/feedback/reports/reports.htm",
                "title": "Reports",
                "content": "Surveys surveys surveys surveys surveys.",
            },
        ])
        # "surveys" is in the title of the first article — should rank first
        results = find_relevant_articles("surveys", top_n=2)
        self.assertEqual(
            results[0]["url"],
            "https://help.nice-incontact.com/content/feedback/surveys/surveys.htm",
        )

    def test_stop_words_excluded_from_scoring(self):
        from retriever import find_relevant_articles
        self._set_articles([
            {
                "url": "https://help.nice-incontact.com/content/feedback/surveys/surveys.htm",
                "title": "Surveys",
                "content": "Survey content.",
            },
        ])
        # Query is all stop-words — should return empty (no meaningful tokens)
        results = find_relevant_articles("how do i")
        self.assertEqual(results, [])

    def test_zero_score_articles_excluded(self):
        from retriever import find_relevant_articles
        self._set_articles([
            {
                "url": "https://help.nice-incontact.com/content/feedback/admin/users.htm",
                "title": "Users",
                "content": "Manage user accounts.",
            },
        ])
        results = find_relevant_articles("NPS scores", top_n=4)
        # No overlap with NPS / scores — should return nothing
        self.assertEqual(results, [])

    def test_knowledge_base_loaded_false_when_empty(self):
        self._set_articles([])
        from retriever import knowledge_base_loaded
        self.assertFalse(knowledge_base_loaded())

    def test_knowledge_base_loaded_true_when_articles_present(self):
        self._set_articles([{"url": "u", "title": "t", "content": "c"}])
        from retriever import knowledge_base_loaded
        self.assertTrue(knowledge_base_loaded())

    def test_format_context_block_empty(self):
        from retriever import format_context_block
        self.assertEqual(format_context_block([]), "")

    def test_format_context_block_contains_title_and_url(self):
        from retriever import format_context_block
        block = format_context_block([
            {
                "url": "https://help.nice-incontact.com/content/feedback/surveys/surveys.htm",
                "title": "Surveys",
                "content": "Some content here.",
            }
        ])
        self.assertIn("Surveys", block)
        self.assertIn("help.nice-incontact.com", block)
        self.assertIn("Some content here.", block)


class TestCrawlerHelpers(unittest.TestCase):
    """Unit tests for crawl.py helper functions (no network calls)."""

    def test_is_feedback_url_accepts_feedback_path(self):
        from crawl import is_feedback_url
        self.assertTrue(
            is_feedback_url(
                "https://help.nice-incontact.com/content/feedback/surveys/surveys.htm"
            )
        )

    def test_is_feedback_url_rejects_other_product(self):
        from crawl import is_feedback_url
        self.assertFalse(
            is_feedback_url(
                "https://help.nice-incontact.com/content/workforce/wfm.htm"
            )
        )

    def test_is_feedback_url_rejects_wrong_host(self):
        from crawl import is_feedback_url
        self.assertFalse(
            is_feedback_url("https://example.com/content/feedback/foo.htm")
        )

    def test_is_feedback_url_rejects_non_htm(self):
        from crawl import is_feedback_url
        self.assertFalse(
            is_feedback_url(
                "https://help.nice-incontact.com/content/feedback/image.png"
            )
        )

    def test_normalize_url_strips_fragment(self):
        from crawl import normalize_url
        self.assertEqual(
            normalize_url(
                "https://help.nice-incontact.com/content/feedback/surveys.htm#section1"
            ),
            "https://help.nice-incontact.com/content/feedback/surveys.htm",
        )

    def test_fetch_page_returns_none_on_http_error(self):
        from crawl import fetch_page
        import requests
        session = MagicMock(spec=requests.Session)
        session.get.return_value = MagicMock(
            raise_for_status=MagicMock(side_effect=requests.HTTPError("404"))
        )
        title, content, links = fetch_page(session, "https://help.nice-incontact.com/content/feedback/foo.htm")
        self.assertIsNone(title)
        self.assertIsNone(content)
        self.assertEqual(links, [])

    def test_fetch_page_extracts_title_and_links(self):
        from crawl import fetch_page
        import requests

        html = """<html><body>
            <h1>Survey Designer</h1>
            <p>Use the survey designer to build surveys.</p>
            <a href="/content/feedback/surveys/questiontypes.htm">Question Types</a>
            <a href="/content/workforce/scheduling.htm">Scheduling</a>
            <a href="https://example.com/other.htm">External</a>
        </body></html>"""

        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()
        mock_resp.text = html
        mock_resp.headers = {"Content-Type": "text/html; charset=utf-8"}

        session = MagicMock(spec=requests.Session)
        session.get.return_value = mock_resp

        title, content, links = fetch_page(
            session,
            "https://help.nice-incontact.com/content/feedback/surveys/surveydesigner.htm",
        )

        self.assertEqual(title, "Survey Designer")
        self.assertIn("survey designer", content.lower())
        # Only the feedback link should be collected
        self.assertEqual(len(links), 1)
        self.assertIn("questiontypes.htm", links[0])


if __name__ == "__main__":
    unittest.main()

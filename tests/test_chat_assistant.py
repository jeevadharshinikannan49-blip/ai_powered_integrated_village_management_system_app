import json
import unittest
from unittest.mock import patch
from urllib.error import URLError

from backend.ai.chat_assistant import answer_village_question


def sample_reports():
    return [
        {
            "id": 11,
            "title": "Water pipeline leak damaged road",
            "description": "A leaking pipe floods the road near the school",
            "category": "roads",
            "village": "Karpagam",
            "urgency": 5,
            "public_impact": 4,
            "affected_residents": 120,
        },
        {
            "id": 12,
            "title": "Leaking water pipe near damaged road",
            "description": "Water line leak floods the road beside the school",
            "category": "water",
            "village": "Karpagam",
            "urgency": 4,
            "public_impact": 4,
            "affected_residents": 90,
        },
    ]


class FakeLLMResponse:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit):
        return b'{"choices":[{"message":{"content":"Based on the report metadata."}}]}'


class ChatAssistantTests(unittest.TestCase):
    def test_priority_prompt_uses_live_report_titles_and_scores(self):
        with patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
            result = answer_village_question("Top priority issues", sample_reports())

        self.assertEqual("local", result["mode"])
        self.assertIn("#11", result["answer"])
        self.assertIn("High", result["answer"])

    def test_grievance_summary_uses_current_counts(self):
        with patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
            result = answer_village_question("Summarize grievances", sample_reports())

        self.assertIn("2 registered reports", result["answer"])
        self.assertIn("roads: 1", result["answer"])
        self.assertIn("water: 1", result["answer"])

    def test_road_water_prompt_reports_text_linkage(self):
        with patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
            result = answer_village_question("Connect road & water problems", sample_reports())

        self.assertIn("text similarity", result["answer"])
        self.assertIn("#11", result["answer"])
        self.assertIn("#12", result["answer"])

    def test_tamil_prompt_returns_tamil_summary(self):
        with patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
            result = answer_village_question("Tamil summary", sample_reports())

        self.assertIn("பிரச்சினைப் பதிவுகள்", result["answer"])

    def test_llm_network_failure_falls_back_to_local_data(self):
        with (
            patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"}),
            patch("backend.ai.chat_assistant.urlopen", side_effect=URLError("offline")),
        ):
            result = answer_village_question("Top priority issues", sample_reports())

        self.assertEqual("local", result["mode"])
        self.assertIn("#11", result["answer"])

    def test_configured_llm_receives_metadata_without_report_text(self):
        captured = {}

        def capture_request(request, timeout):
            captured["body"] = json.loads(request.data.decode("utf-8"))
            captured["timeout"] = timeout
            return FakeLLMResponse()

        with (
            patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"}),
            patch("backend.ai.chat_assistant.urlopen", side_effect=capture_request),
        ):
            result = answer_village_question("Summarize grievances", sample_reports())

        user_content = captured["body"]["messages"][1]["content"]
        report_context = user_content.split("Village problem data (JSON): ", 1)[1].split(
            "\n\nQuestion:", 1
        )[0]
        serialized = json.dumps(report_context)
        context = json.loads(report_context)
        self.assertEqual("llm", result["mode"])
        self.assertNotIn("Water pipeline leak damaged road", serialized)
        self.assertNotIn("A leaking pipe floods the road near the school", serialized)
        self.assertEqual(11, context["reports"][0]["report_id"])
        self.assertEqual(8, captured["timeout"])

    def test_empty_database_returns_clear_fallback(self):
        with patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
            result = answer_village_question("Summarize grievances", [])

        self.assertEqual("local", result["mode"])
        self.assertIn("no registered problem reports", result["answer"])


if __name__ == "__main__":
    unittest.main()

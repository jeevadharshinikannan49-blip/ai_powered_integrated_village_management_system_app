import unittest

from backend.ai.priority_ranking import rank_problems
from backend.ai.problem_detection import find_related_problems, recommend_action
from backend.ai.voice_assistant import answer_village_question


class ProblemDetectionTests(unittest.TestCase):
    def test_related_text_is_grouped_and_unrelated_reports_are_not(self):
        problems = [
            {
                "id": 1,
                "title": "Water pipeline leakage",
                "description": "A leak is flooding the street near the school",
                "village": "Karpagam",
            },
            {
                "id": 2,
                "title": "Pipeline water leak",
                "description": "Water from the leaking pipe has flooded the road",
                "village": "Karpagam",
            },
            {
                "id": 3,
                "title": "School roof needs repair",
                "description": "Rainwater enters two classrooms",
                "village": "Karpagam",
            },
        ]

        related = find_related_problems(problems, similarity_threshold=0.2)

        self.assertIn(2, [item["id"] for item in related[1]])
        self.assertNotIn(3, [item["id"] for item in related[1]])

    def test_recommendation_uses_known_category_and_fallback(self):
        self.assertIn("water line", recommend_action({"category": "water"}))
        self.assertIn("Verify the report", recommend_action({"category": "other"}))


class PriorityRankingTests(unittest.TestCase):
    def test_priority_levels_and_descending_order(self):
        reports = [
            {"id": 1, "urgency": 1, "public_impact": 1, "affected_residents": 0},
            {"id": 2, "urgency": 3, "public_impact": 2, "affected_residents": 0},
            {"id": 3, "urgency": 5, "public_impact": 5, "affected_residents": 0},
        ]

        ranked = rank_problems(reports)

        self.assertEqual(["High", "Medium", "Low"], [item["priority"] for item in ranked])
        self.assertEqual([3, 2, 1], [item["id"] for item in ranked])

    def test_empty_input_is_empty(self):
        self.assertEqual([], rank_problems([]))


class VoiceAssistantTests(unittest.TestCase):
    def test_answers_use_supplied_live_counts(self):
        metrics = {
            "problems": 8,
            "high_priority": 2,
            "reported_villages": 3,
        }

        self.assertIn("8", answer_village_question("புகார்கள் எத்தனை", metrics))
        self.assertIn("3", answer_village_question("கிராமங்கள்", metrics))

    def test_empty_transcript_requests_a_question(self):
        self.assertIn("கேள்வியை", answer_village_question("", {}))


if __name__ == "__main__":
    unittest.main()

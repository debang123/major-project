"""End-to-end engine regression test for the real adaptive loop."""
import unittest
from app.database import connection, init_db
from app import engine


class AdaptiveFlowTest(unittest.TestCase):
    def setUp(self):
        init_db()
        self.learner = engine.create_learner({
            "name": "Demo learner", "goal": "Become an AI Engineer", "target_role": "AI Engineer",
            "experience": "Intermediate", "weekly_hours": 10, "timeline": "6 months",
            "preferences": {"resource_type": "Mixed"},
            "proficiencies": {"Python Basics": 80, "NumPy": 70, "Statistics": 70, "Machine Learning Basics": 45},
        })

    def tearDown(self):
        c = connection()
        for table in ("recommendation_history", "adaptive_events", "progress_events", "feedback", "assessments", "roadmap_items", "roadmaps", "proficiencies"):
            c.execute(f"DELETE FROM {table} WHERE learner_id=?" if table != "roadmap_items" else "DELETE FROM roadmap_items WHERE roadmap_id IN (SELECT id FROM roadmaps WHERE learner_id=?)", (self.learner,))
        c.execute("DELETE FROM learners WHERE id=?", (self.learner,))
        c.commit(); c.close()

    def test_poor_assessment_inserts_remediation_and_replans(self):
        before = engine.state(self.learner)
        ml = next(x for x in before["roadmap"] if x["skill"] == "Machine Learning Basics")
        self.assertIn(ml["status"], ("AVAILABLE", "IN_PROGRESS"))
        old = next(x["current_level"] for x in before["gaps"] if x["skill"] == "Machine Learning Basics")
        result = engine.submit_assessment(self.learner, ml["id"], {})
        after = engine.state(self.learner)
        new = next(x["current_level"] for x in after["gaps"] if x["skill"] == "Machine Learning Basics")
        remedial = next(x for x in after["roadmap"] if x["skill"] == "Machine Learning Basics" and x["is_remedial"])
        self.assertFalse(result["passed"])
        self.assertLess(new, old)
        self.assertEqual(remedial["status"], "IN_PROGRESS")
        self.assertEqual(after["next_action"]["item_id"], remedial["id"])
        engine.save_feedback(self.learner, remedial["id"], "Too Difficult", "Helpful", "Need smaller practice blocks")
        self.assertTrue(any(x["event_type"] == "FEEDBACK_ADAPTATION" for x in engine.state(self.learner)["adaptive_insights"]))
        engine.complete_item(self.learner, remedial["id"], 3)
        final = engine.state(self.learner)
        downstream = next(x for x in final["roadmap"] if x["skill"] == "Neural Networks")
        self.assertIn(downstream["status"], ("AVAILABLE", "IN_PROGRESS"))
        self.assertTrue(final["recommendations"])
        self.assertIn("Today", engine.tutor(self.learner, "What should I study today?"))


if __name__ == "__main__":
    unittest.main()


# Import Python's built-in testing library.
import unittest

# Import the function we want to test.
from planner import create_project_brief


class TestProjectPlanner(unittest.TestCase):

    # Test 1: Valid project details.
    def test_valid_project(self):
        brief = create_project_brief(
            "AI chatbot", "Beginner", 0, 7
        )

        self.assertEqual(brief["budget_inr"], 0)
        self.assertEqual(brief["deadline_days"], 7)
        self.assertEqual(len(brief["constraints"]), 2)

    # Test 2: Empty project ideas are rejected.
    def test_empty_idea(self):
        with self.assertRaises(ValueError):
            create_project_brief("", "Beginner", 0, 7)

    # Test 3: Negative budgets are rejected.
    def test_negative_budget(self):
        with self.assertRaises(ValueError):
            create_project_brief("AI chatbot", "Beginner", -100, 7)


# Run all tests.
if __name__ == "__main__":
    unittest.main()

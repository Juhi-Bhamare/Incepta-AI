
# ==========================================
# INCEPTA AI - OFFLINE CODE GENERATOR TEST
# ==========================================

import json
import unittest
from types import SimpleNamespace

from code_generator import (
    generate_starter_code,
    GeneratedProject,
    validate_generated_files,
)


# This class pretends to be Gemini.
class FakeGeminiModels:

    def generate_content(self, **kwargs):

        # Return sample generated code instead of
        # contacting the real Gemini API.
        fake_result = {
            "files": [
                {
                    "path": "app.py",
                    "content": "print('Hello from Incepta!')",
                    "explanation": "A simple Python starter file."
                }
            ],
            "instructions": [
                "Run the file using python app.py"
            ]
        }

        return SimpleNamespace(
            text=json.dumps(fake_result)
        )


class TestCodeGenerator(unittest.TestCase):

    def test_generate_code_offline(self):

        # Build a fake Gemini client.
        client = SimpleNamespace(
            models=FakeGeminiModels()
        )

        # Create a sample approved plan.
        plan = {
            "problem": "Students need help",
            "main_feature": "AI chatbot",
            "technologies": ["Python"]
        }

        # Test our actual code generator.
        result = generate_starter_code(
            client,
            plan
        )

        self.assertEqual(
            result["files"][0]["path"],
            "app.py"
        )

    def test_reject_unsafe_filename(self):

        # Check that parent-directory traversal
        # is rejected by our validator.
        project = GeneratedProject(
            files=[
                {
                    "path": "../unsafe.py",
                    "content": "print('test')",
                    "explanation": "Test file"
                }
            ]
        )

        with self.assertRaises(ValueError):
            validate_generated_files(project)


if __name__ == "__main__":
    unittest.main()

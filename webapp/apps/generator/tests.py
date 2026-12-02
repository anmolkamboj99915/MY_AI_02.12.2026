from django.test import SimpleTestCase

from .views.v1.utils import validate_prompt


class ValidatePromptTests(SimpleTestCase):
    def test_rejects_non_object_json_payload(self):
        prompt, error = validate_prompt([], "request-1")

        self.assertIsNone(prompt)
        self.assertEqual(error.status_code, 400)
        self.assertEqual(error.json()["message"], "JSON body must be an object")

    def test_rejects_non_string_prompt(self):
        prompt, error = validate_prompt({"prompt": 123}, "request-1")

        self.assertIsNone(prompt)
        self.assertEqual(error.status_code, 400)
        self.assertEqual(error.json()["message"], "Prompt must be a string")

    def test_rejects_whitespace_only_prompt(self):
        prompt, error = validate_prompt({"prompt": "   "}, "request-1")

        self.assertIsNone(prompt)
        self.assertEqual(error.status_code, 400)
        self.assertEqual(error.json()["message"], "Prompt is required")

    def test_preserves_valid_prompt_without_mutation(self):
        expected = "  Build a Django application  "
        prompt, error = validate_prompt({"prompt": expected}, "request-1")

        self.assertIsNone(error)
        self.assertEqual(prompt, expected)

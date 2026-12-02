from django.test import SimpleTestCase

from apps.generator.views.v1.utils import validate_prompt


class ValidatePromptTests(SimpleTestCase):
    def test_rejects_non_object_json_body(self):
        for body in ([], "prompt", 42, None):
            with self.subTest(body=body):
                prompt, error = validate_prompt(body, "request-1")
                self.assertIsNone(prompt)
                self.assertEqual(error.status_code, 400)

    def test_rejects_missing_prompt(self):
        prompt, error = validate_prompt({}, "request-1")
        self.assertIsNone(prompt)
        self.assertEqual(error.status_code, 400)

    def test_rejects_non_string_prompt(self):
        prompt, error = validate_prompt({"prompt": ["not", "text"]}, "request-1")
        self.assertIsNone(prompt)
        self.assertEqual(error.status_code, 400)

    def test_rejects_whitespace_only_prompt(self):
        prompt, error = validate_prompt({"prompt": "   "}, "request-1")
        self.assertIsNone(prompt)
        self.assertEqual(error.status_code, 400)

    def test_strips_prompt_whitespace(self):
        prompt, error = validate_prompt({"prompt": "  Create a Django app  "}, "request-1")
        self.assertIsNone(error)
        self.assertEqual(prompt, "Create a Django app")

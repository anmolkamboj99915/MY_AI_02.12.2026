from django.test import RequestFactory, SimpleTestCase

from .views.v1.utils import (
    parse_json_body,
    validate_json_request,
    validate_post_request,
    validate_prompt,
)


class GenerateRequestValidationTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.request_id = "request-1"

    def test_rejects_non_post_method(self):
        request = self.factory.get("/api/generate/generate/")

        response = validate_post_request(request, self.request_id)

        self.assertEqual(response.status_code, 405)

    def test_rejects_non_json_content_type(self):
        request = self.factory.post(
            "/api/generate/generate/",
            data="{}",
            content_type="text/plain",
        )

        response = validate_json_request(request, self.request_id)

        self.assertEqual(response.status_code, 400)

    def test_accepts_json_content_type_with_charset(self):
        request = self.factory.post(
            "/api/generate/generate/",
            data="{}",
            content_type="application/json; charset=utf-8",
        )

        response = validate_json_request(request, self.request_id)

        self.assertIsNone(response)

    def test_rejects_empty_json_body(self):
        request = self.factory.post(
            "/api/generate/generate/",
            data=b"",
            content_type="application/json",
        )

        body, error = parse_json_body(request, self.request_id)

        self.assertIsNone(body)
        self.assertEqual(error.status_code, 400)

    def test_rejects_malformed_json_body(self):
        request = self.factory.post(
            "/api/generate/generate/",
            data=b'{"prompt":',
            content_type="application/json",
        )

        body, error = parse_json_body(request, self.request_id)

        self.assertIsNone(body)
        self.assertEqual(error.status_code, 400)

    def test_rejects_invalid_utf8_json_body(self):
        request = self.factory.post(
            "/api/generate/generate/",
            data=b"\xff",
            content_type="application/json",
        )

        body, error = parse_json_body(request, self.request_id)

        self.assertIsNone(body)
        self.assertEqual(error.status_code, 400)

    def test_rejects_non_object_json_payload(self):
        prompt, error = validate_prompt([], self.request_id)

        self.assertIsNone(prompt)
        self.assertEqual(error.status_code, 400)
        self.assertEqual(error.json()["message"], "JSON body must be an object")

    def test_rejects_non_string_prompt(self):
        prompt, error = validate_prompt({"prompt": 123}, self.request_id)

        self.assertIsNone(prompt)
        self.assertEqual(error.status_code, 400)
        self.assertEqual(error.json()["message"], "Prompt must be a string")

    def test_rejects_whitespace_only_prompt(self):
        prompt, error = validate_prompt({"prompt": "   "}, self.request_id)

        self.assertIsNone(prompt)
        self.assertEqual(error.status_code, 400)
        self.assertEqual(error.json()["message"], "Prompt is required")

    def test_rejects_missing_prompt(self):
        prompt, error = validate_prompt({}, self.request_id)

        self.assertIsNone(prompt)
        self.assertEqual(error.status_code, 400)
        self.assertEqual(error.json()["message"], "Prompt is required")

    def test_preserves_valid_prompt_without_mutation(self):
        expected = "  Build a Django application  "
        prompt, error = validate_prompt({"prompt": expected}, self.request_id)

        self.assertIsNone(error)
        self.assertEqual(prompt, expected)

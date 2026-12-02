import json
from unittest.mock import ANY, patch

from django.test import RequestFactory, SimpleTestCase

from core.main_course.tasks.v1.job_executor import execute_generation
from core.main_course.tasks.v1.main import run_generation_job

from .views.v1.generate_view import generate as generate_request
from .views.v1.status_view import job_status as read_job_status
from .views.v1.utils import (
    parse_json_body,
    validate_json_request,
    validate_post_request,
    validate_prompt,
)


def response_json(response):
    return json.loads(response.content.decode("utf-8"))


class GenerateRequestValidationTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.request_id = "request-1"

    def test_rejects_non_post_method(self):
        request = self.factory.get("/api/generate/generate/")

        response = validate_post_request(request, self.request_id)

        self.assertEqual(response.status_code, 405)
        self.assertEqual(response["Allow"], "POST")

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

    def test_accepts_case_insensitive_json_media_type(self):
        request = self.factory.post(
            "/api/generate/generate/",
            data="{}",
            content_type="Application/JSON",
        )

        response = validate_json_request(request, self.request_id)

        self.assertIsNone(response)

    def test_rejects_json_media_type_with_invalid_suffix(self):
        request = self.factory.post(
            "/api/generate/generate/",
            data="{}",
            content_type="application/jsonx",
        )

        response = validate_json_request(request, self.request_id)

        self.assertEqual(response.status_code, 400)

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
        self.assertEqual(response_json(error)["message"], "JSON body must be an object")

    def test_rejects_non_string_prompt(self):
        prompt, error = validate_prompt({"prompt": 123}, self.request_id)

        self.assertIsNone(prompt)
        self.assertEqual(error.status_code, 400)
        self.assertEqual(response_json(error)["message"], "Prompt must be a string")

    def test_rejects_whitespace_only_prompt(self):
        prompt, error = validate_prompt({"prompt": "   "}, self.request_id)

        self.assertIsNone(prompt)
        self.assertEqual(error.status_code, 400)
        self.assertEqual(response_json(error)["message"], "Prompt is required")

    def test_rejects_missing_prompt(self):
        prompt, error = validate_prompt({}, self.request_id)

        self.assertIsNone(prompt)
        self.assertEqual(error.status_code, 400)
        self.assertEqual(response_json(error)["message"], "Prompt is required")

    def test_preserves_valid_prompt_without_mutation(self):
        expected = "  Build a Django application  "
        prompt, error = validate_prompt({"prompt": expected}, self.request_id)

        self.assertIsNone(error)
        self.assertEqual(prompt, expected)



class GenerateViewDispatchTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def make_valid_request(self):
        return self.factory.post(
            "/api/generate/generate/",
            data=json.dumps({"prompt": "Build a small Django app"}),
            content_type="application/json",
        )

    def test_starts_worker_after_creating_job(self):
        with (
            patch("apps.generator.views.v1.generate_view.JobManager.create_job") as create_job,
            patch("apps.generator.views.v1.generate_view.threading.Thread") as thread_class,
        ):
            response = generate_request(self.make_valid_request())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response_json(response)["status"], "accepted")
        create_job.assert_called_once()
        thread_class.return_value.start.assert_called_once()

    def test_marks_job_failed_when_worker_dispatch_raises(self):
        with (
            patch("apps.generator.views.v1.generate_view.JobManager.create_job") as create_job,
            patch("apps.generator.views.v1.generate_view.JobManager.fail_job") as fail_job,
            patch("apps.generator.views.v1.generate_view.threading.Thread") as thread_class,
        ):
            thread_class.return_value.start.side_effect = RuntimeError("thread capacity exhausted")
            response = generate_request(self.make_valid_request())

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response_json(response)["status"], "error")
        create_job.assert_called_once()
        fail_job.assert_called_once()
        self.assertIn("Background worker dispatch failed", fail_job.call_args.args[1])

    def test_raw_prompt_content_is_not_written_to_logs(self):
        prompt = "private prompt content"
        request = self.factory.post(
            "/api/generate/generate/",
            data=json.dumps({"prompt": prompt}),
            content_type="application/json",
        )

        with (
            patch("apps.generator.views.v1.generate_view.logger.info") as logger_info,
            patch("apps.generator.views.v1.generate_view.JobManager.create_job"),
            patch("apps.generator.views.v1.generate_view.threading.Thread"),
        ):
            response = generate_request(request)

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(prompt, repr(logger_info.call_args_list))
        logger_info.assert_any_call(
            "API request received",
            extra={"request_id": ANY, "prompt_length": len(prompt)},
        )



class JobStatusViewTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_rejects_non_get_method(self):
        request = self.factory.post("/api/generate/status/job-1/")

        with patch("apps.generator.views.v1.status_view.JobManager.get_job") as get_job:
            response = read_job_status(request, "job-1")

        self.assertEqual(response.status_code, 405)
        self.assertEqual(response["Allow"], "GET")
        get_job.assert_not_called()

    def test_returns_not_found_for_unknown_job(self):
        request = self.factory.get("/api/generate/status/job-1/")

        with patch(
            "apps.generator.views.v1.status_view.JobManager.get_job",
            return_value=None,
        ):
            response = read_job_status(request, "job-1")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response_json(response)["message"], "Job not found")

    def test_returns_existing_job_state(self):
        request = self.factory.get("/api/generate/status/job-1/")
        job = {"job_id": "job-1", "status": "running", "progress": "starting"}

        with patch(
            "apps.generator.views.v1.status_view.JobManager.get_job",
            return_value=job,
        ):
            response = read_job_status(request, "job-1")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response_json(response)["job"], job)



class ExecuteGenerationResultTests(SimpleTestCase):
    def run_with_result(self, generation_result):
        with (
            patch(
                "core.functions.services.project_service.generate_project",
                return_value=generation_result,
            ),
            patch("core.main_course.tasks.v1.job_executor.JobManager.update_job"),
            patch("core.main_course.tasks.v1.job_executor.JobManager.complete_job") as complete_job,
            patch("core.main_course.tasks.v1.job_executor.JobManager.fail_job") as fail_job,
        ):
            result = execute_generation("job-1", "Build a Django app", "request-1")

        return result, complete_job, fail_job

    def test_only_explicit_success_marks_job_completed(self):
        generation_result = {"status": "success", "project_name": "demo"}

        result, complete_job, fail_job = self.run_with_result(generation_result)

        self.assertEqual(result, generation_result)
        complete_job.assert_called_once_with(
            "job-1",
            generation_result,
            request_id="request-1",
        )
        fail_job.assert_not_called()

    def test_failed_generation_result_marks_job_failed(self):
        generation_result = {"status": "failed", "errors": ["planner failed"]}

        result, complete_job, fail_job = self.run_with_result(generation_result)

        self.assertEqual(result, generation_result)
        fail_job.assert_called_once_with(
            "job-1",
            ["planner failed"],
            request_id="request-1",
        )
        complete_job.assert_not_called()

    def test_unexpected_generation_status_cannot_mark_job_completed(self):
        result, complete_job, fail_job = self.run_with_result({"status": "pending"})

        self.assertEqual(result["status"], "failed")
        self.assertIn("Invalid generation result", result["errors"][0])
        fail_job.assert_called_once()
        complete_job.assert_not_called()

    def test_non_dictionary_generation_result_cannot_mark_job_completed(self):
        result, complete_job, fail_job = self.run_with_result(None)

        self.assertEqual(result["status"], "failed")
        self.assertIn("Invalid generation result", result["errors"][0])
        fail_job.assert_called_once()
        complete_job.assert_not_called()



class GenerationWorkerInitializationTests(SimpleTestCase):
    def test_initialization_failure_marks_job_failed(self):
        with (
            patch(
                "core.main_course.tasks.v1.main.ensure_and_start_job",
                side_effect=RuntimeError("job initialization failed"),
            ),
            patch("core.main_course.tasks.v1.main.JobManager.fail_job") as fail_job,
            patch("core.main_course.tasks.v1.main.logger.error"),
        ):
            with self.assertRaisesMessage(RuntimeError, "job initialization failed"):
                run_generation_job("job-1", "Build a Django app", "request-1")

        fail_job.assert_called_once_with(
            "job-1",
            "job initialization failed",
            request_id="request-1",
        )

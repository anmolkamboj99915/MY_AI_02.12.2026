import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import ANY, Mock, patch

from django.test import RequestFactory, SimpleTestCase

from core.main_course.tasks.v1.job_executor import execute_generation
from core.main_course.tasks.v1.main import run_generation_job
from core.functions.agents.reviewer_agent.v1.parser import parse_response
from core.functions.services.project_service.v1.review_handler import run_reviewer
from core.functions.services.project_service.v1.validation_handler import run_validation_and_fix
from core.functions.services.project_service.v1.debug_handler import run_debugger
from core.functions.services.project_service.v1.build_handler import run_builder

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



class ReviewerParserTests(SimpleTestCase):
    def test_parses_nested_issue_objects(self):
        response = (
            '{"issues":[{"problem":"Missing import","severity":"high"}]}'
        )

        issues = parse_response(response, "app.py")

        self.assertEqual(
            issues,
            [{
                "file": "app.py",
                "problem": "Missing import",
                "severity": "high",
            }],
        )

    def test_accepts_valid_empty_issue_list(self):
        self.assertEqual(parse_response('{"issues":[]}', "app.py"), [])

    def test_rejects_malformed_nested_json(self):
        with self.assertRaises(ValueError):
            parse_response(
                '{"issues":[{"problem":"Missing import","severity":"high"}',
                "app.py",
            )


class ReviewHandlerFailClosedTests(SimpleTestCase):
    def run_review(self, reviewer, files=("app.py",), create_files=True):
        with tempfile.TemporaryDirectory() as project_path:
            for file_path in (files if create_files else ()):
                if file_path.startswith("../"):
                    continue
                full_path = Path(project_path, file_path)
                full_path.parent.mkdir(parents=True, exist_ok=True)
                full_path.write_text("value = 1\n", encoding="utf-8")

            warnings = []
            result = run_reviewer(
                {"reviewer": reviewer},
                project_path,
                list(files),
                "project context",
                "prompt",
                [],
                warnings,
                "request-1",
            )
            return result, warnings

    def test_reviewer_exception_is_not_reported_as_clean_review(self):
        reviewer = Mock()
        reviewer.review.side_effect = RuntimeError("LLM unavailable")

        result, warnings = self.run_review(reviewer)

        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["errors"], ["REVIEWER_EXECUTION_FAILED"])
        self.assertTrue(warnings)

    def test_invalid_reviewer_response_fails_closed(self):
        reviewer = Mock()
        reviewer.review.return_value = {"unexpected": []}

        result, _ = self.run_review(reviewer)

        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["errors"], ["INVALID_REVIEWER_RESPONSE"])

    def test_missing_generated_file_fails_review(self):
        reviewer = Mock()

        result, _ = self.run_review(reviewer, files=("missing.py",), create_files=False)

        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["errors"], ["REVIEW_INPUT_INCOMPLETE"])
        reviewer.review.assert_not_called()

    def test_valid_empty_review_is_explicit_success(self):
        reviewer = Mock()
        reviewer.review.return_value = {"issues": []}

        result, _ = self.run_review(reviewer)

        self.assertEqual(result, {
            "status": "success",
            "issues": [],
            "errors": [],
        })


class ValidationReviewerGateTests(SimpleTestCase):
    def run_validation(self, reviewer):
        with tempfile.TemporaryDirectory() as project_path:
            Path(project_path, "app.py").write_text("value = 1\n", encoding="utf-8")
            validator = Mock()
            validator.validate.return_value = {"valid": True, "errors": []}
            fixer = Mock()
            result = run_validation_and_fix(
                components={
                    "reviewer": reviewer,
                    "validator": validator,
                    "fixer": fixer,
                },
                project_name=project_path,
                review_result=None,
                prompt="Build an app",
                context="project context",
                steps=[],
                warnings=[],
                errors=[],
                request_id="request-1",
                job_id="job-1",
                files=["app.py"],
            )
            return result, validator, fixer

    def test_reviewer_issues_block_success_even_when_validator_is_valid(self):
        reviewer = Mock()
        reviewer.review.return_value = {
            "issues": [{
                "file": "app.py",
                "problem": "Missing test coverage",
                "severity": "medium",
            }]
        }

        result, validator, fixer = self.run_validation(reviewer)

        self.assertFalse(result["valid"])
        self.assertIn("review_issues", result)
        validator.validate.assert_called_once()
        fixer.fix.assert_not_called()

    def test_reviewer_exception_blocks_validation_success(self):
        reviewer = Mock()
        reviewer.review.side_effect = RuntimeError("LLM unavailable")

        result, validator, fixer = self.run_validation(reviewer)

        self.assertFalse(result["valid"])
        self.assertEqual(result["errors"], ["REVIEWER_FAILED"])
        validator.validate.assert_not_called()
        fixer.fix.assert_not_called()


    def test_post_fix_reviewer_issues_block_success(self):
        issue = {
            "file": "app.py",
            "problem": "Missing test coverage",
            "severity": "medium",
        }
        reviewer = Mock()
        reviewer.review.side_effect = [
            {"issues": []},
            {"issues": [issue]},
        ]
        validator = Mock()
        validator.validate.side_effect = [
            {"valid": False, "errors": ["Syntax error in app.py"]},
            {"valid": True, "errors": []},
        ]
        fixer = Mock()

        with tempfile.TemporaryDirectory() as project_path:
            Path(project_path, "app.py").write_text("value = 1\\n", encoding="utf-8")
            result = run_validation_and_fix(
                components={
                    "reviewer": reviewer,
                    "validator": validator,
                    "fixer": fixer,
                },
                project_name=project_path,
                review_result=None,
                prompt="Build an app",
                context="project context",
                steps=[],
                warnings=[],
                errors=[],
                request_id="request-1",
                job_id="job-1",
                files=["app.py"],
            )

        self.assertFalse(result["valid"])
        self.assertEqual(result["review_issues"], [issue])
        self.assertEqual(reviewer.review.call_count, 2)
        fixer.fix.assert_called_once()



class DebuggerFixerContractTests(SimpleTestCase):
    def test_debugger_passes_context_to_project_context_parameter(self):
        project_path = "projects/demo"
        project_context = "Django project context"
        diagnosis = {"diagnoses": [{"file": "app.py"}]}
        debugger = Mock()
        debugger.debug.return_value = diagnosis
        fixer = Mock()
        validator = Mock()
        validator.validate.return_value = {"valid": True, "errors": []}

        result = run_debugger(
            components={
                "debugger": debugger,
                "fixer": fixer,
                "validator": validator,
            },
            project_name=project_path,
            validation_result={
                "valid": False,
                "errors": ["Syntax error in app.py"],
            },
            context=project_context,
            steps=[],
            errors=[],
            request_id="request-1",
            job_id="job-1",
        )

        self.assertEqual(result, "RESOLVED")
        fixer.fix.assert_called_once_with(
            project_path,
            diagnosis,
            project_context=project_context,
            request_id="request-1",
        )



class LLMProviderConfigurationTests(SimpleTestCase):
    def test_openrouter_only_initializes_without_openai_client(self):
        from core.main_course.llm.v1.main import LLMClient

        with (
            patch(
                "core.main_course.llm.v1.provider_manager.OPENAI_API_KEY",
                None,
            ),
            patch(
                "core.main_course.llm.v1.provider_manager.OPENROUTER_API_KEY",
                "test-openrouter-key",
            ),
            patch(
                "core.main_course.llm.v1.provider_manager.MISTRAL_API_KEY",
                None,
            ),
            patch(
                "core.main_course.llm.v1.provider_manager.test_provider",
            ) as test_provider,
        ):
            client = LLMClient()

        self.assertIsNone(client.openai_client)
        self.assertEqual(client.providers, ["openrouter"])
        self.assertEqual(client.current_provider, "openrouter")
        test_provider.assert_called_once_with(client, "openrouter")


class ActiveDebuggerControllerContractTests(SimpleTestCase):
    def test_controller_exposes_legacy_debugger_interface(self):
        from core.functions.agents.debugger_agent.debugger_controller import (
            DebuggerAgent as DebuggerController,
        )

        controller = DebuggerController.__new__(DebuggerController)
        controller.v1 = Mock()
        expected = {"diagnoses": [{"file": "app.py", "code": "value = 1"}]}
        controller.v1.debug.return_value = expected

        result = controller.debug(
            "projects/demo",
            [{"file": "app.py", "message": "syntax error"}],
            project_context="project context",
            request_id="request-1",
        )

        self.assertEqual(result, expected)
        controller.v1.debug.assert_called_once_with(
            "projects/demo",
            [{"file": "app.py", "message": "syntax error"}],
            project_context="project context",
            request_id="request-1",
        )


class LLMProviderRetryTests(SimpleTestCase):
    def test_retry_uses_configured_provider_order_only(self):
        from core.main_course.llm.v1.retry_handler import call_with_retry

        client = SimpleNamespace(providers=["openrouter", "mistral"])
        with (
            patch(
                "core.main_course.llm.v1.retry_handler.call_provider",
                side_effect=[
                    RuntimeError("OpenRouter unavailable"),
                    RuntimeError("OpenRouter unavailable"),
                    "Mistral response",
                ],
            ) as call_provider,
            patch("core.main_course.llm.v1.retry_handler.time.sleep"),
        ):
            result = call_with_retry(client, "openrouter", "test prompt")

        self.assertEqual(result, "Mistral response")
        self.assertEqual(
            [call.args[1] for call in call_provider.call_args_list],
            ["openrouter", "openrouter", "mistral"],
        )

    def test_single_provider_failure_does_not_try_unconfigured_providers(self):
        from core.main_course.llm.v1.retry_handler import call_with_retry

        client = SimpleNamespace(providers=["openrouter"])
        with (
            patch(
                "core.main_course.llm.v1.retry_handler.call_provider",
                side_effect=RuntimeError("OpenRouter unavailable"),
            ) as call_provider,
            patch("core.main_course.llm.v1.retry_handler.time.sleep"),
        ):
            with self.assertRaisesMessage(RuntimeError, "All LLM providers failed"):
                call_with_retry(client, "openrouter", "test prompt")

        self.assertEqual(call_provider.call_count, 2)
        self.assertEqual(
            [call.args[1] for call in call_provider.call_args_list],
            ["openrouter", "openrouter"],
        )


class PlannerFileListContractTests(SimpleTestCase):
    def run_builder_with_files(self, files, folders=None):
        builder = Mock()
        errors = []
        with patch("core.functions.services.project_service.v1.build_handler.os.makedirs"):
            result = run_builder(
                components={
                    "builder": builder,
                    "generator": Mock(),
                    "validator": Mock(),
                },
                plan={
                    "project_name": "demo",
                    "folders": folders or [],
                    "files": files,
                },
                prompt="Build a Django app",
                steps=[],
                errors=errors,
                request_id="request-1",
            )
        return result, errors, builder

    def test_malformed_file_entry_blocks_partial_build(self):
        result, errors, builder = self.run_builder_with_files(
            ["manage.py", {"purpose": "missing path"}]
        )

        self.assertIsNone(result)
        self.assertIn("PLAN_HAS_INVALID_FILE_ENTRIES", errors)
        builder.build.assert_not_called()

    def test_duplicate_file_paths_block_build(self):
        result, errors, builder = self.run_builder_with_files(
            ["manage.py", {"path": "manage.py"}]
        )

        self.assertIsNone(result)
        self.assertIn("PLAN_HAS_DUPLICATE_FILE_PATHS", errors)
        builder.build.assert_not_called()

    def test_parent_traversal_folder_blocks_build_before_directory_creation(self):
        result, errors, builder = self.run_builder_with_files(
            ["manage.py"],
            folders=["../outside"],
        )

        self.assertIsNone(result)
        self.assertIn("PLAN_HAS_INVALID_FOLDERS", errors)
        builder.build.assert_not_called()

    def test_duplicate_folder_paths_block_build(self):
        result, errors, builder = self.run_builder_with_files(
            ["manage.py"],
            folders=["src", {"name": "src"}],
        )

        self.assertIsNone(result)
        self.assertIn("PLAN_HAS_DUPLICATE_FOLDER_PATHS", errors)
        builder.build.assert_not_called()

    def test_absolute_windows_folder_path_is_rejected(self):
        result, errors, builder = self.run_builder_with_files(
            ["manage.py"],
            folders=[r"C:\\outside"],
        )

        self.assertIsNone(result)
        self.assertIn("PLAN_HAS_INVALID_FOLDERS", errors)
        builder.build.assert_not_called()


class ProjectBuilderFileAccountingTests(SimpleTestCase):
    def test_rejected_file_path_is_included_in_failed_summary(self):
        from core.functions.builder.project_builder.v1.main import ProjectBuilder

        with (
            patch("core.functions.builder.project_builder.v1.main.create_project_root"),
            patch("core.functions.builder.project_builder.v1.main.create_folders"),
            patch(
                "core.functions.builder.project_builder.v1.main.generate_code_for_file",
                return_value="print('ok')",
            ),
            patch(
                "core.functions.builder.project_builder.v1.main.write_file",
                return_value=True,
            ),
            patch(
                "core.functions.dependency.dependency_manager.dependency_manager.DependencyManager"
            ),
            patch("core.functions.memory.project_memory.project_memory.ProjectMemory"),
        ):
            result = ProjectBuilder().build(
                "projects/test-project",
                [],
                ["manage.py", "README"],
                Mock(),
                "Build a Django app",
            )

        self.assertEqual(result["success"], ["manage.py"])
        self.assertEqual(result["failed"], ["README"])
        self.assertEqual(result["total"], 2)
        self.assertEqual(
            result["failure_reasons"]["README"],
            "File path rejected by builder",
        )


class CodeGeneratorProjectContextTests(SimpleTestCase):
    def test_v7_preserves_builder_string_project_context(self):
        from core.functions.agents.code_generator.v7.code_generator import (
            CodeGenerator as CodeGeneratorV7,
        )

        generator = CodeGeneratorV7.__new__(CodeGeneratorV7)
        generator.memory = None
        generator.intelligence = None
        project_context = (
            "{'project_name': 'demo', 'files': ['manage.py', 'apps/core.py']}"
        )

        enriched_context = generator._enrich_context(None, project_context)

        self.assertEqual(
            enriched_context["project_context"],
            project_context,
        )


class DependencyManagerManifestTests(SimpleTestCase):
    def test_merges_imports_without_overwriting_existing_version_pins(self):
        from core.functions.dependency.dependency_manager.dependency_manager import (
            DependencyManager,
        )

        with tempfile.TemporaryDirectory() as project_path:
            requirements_path = Path(project_path, "requirements.txt")
            original = "Django==6.0.3\n# manually pinned\nrequests==2.31.0\n"
            requirements_path.write_text(original, encoding="utf-8")

            manager = DependencyManager()
            manager.dependencies = {"django", "requests", "mistral"}

            result = manager.generate_requirements(project_path)
            updated = requirements_path.read_text(encoding="utf-8")

        self.assertEqual(result["status"], "success")
        self.assertIn("Django==6.0.3", updated)
        self.assertIn("# manually pinned", updated)
        self.assertIn("requests==2.31.0", updated)
        self.assertEqual(updated.count("Django"), 1)
        self.assertEqual(updated.count("requests"), 1)
        self.assertIn("mistral\n", updated)
        self.assertEqual(result["added"], ["mistral"])

    def test_no_dependencies_does_not_create_empty_manifest(self):
        from core.functions.dependency.dependency_manager.dependency_manager import (
            DependencyManager,
        )

        with tempfile.TemporaryDirectory() as project_path:
            manager = DependencyManager()
            result = manager.generate_requirements(project_path)

            self.assertEqual(result["status"], "success")
            self.assertIsNone(result["path"])
            self.assertFalse(Path(project_path, "requirements.txt").exists())

    def test_missing_project_path_returns_structured_failure(self):
        from core.functions.dependency.dependency_manager.dependency_manager import (
            DependencyManager,
        )

        result = DependencyManager().process(
            str(Path(tempfile.gettempdir(), "MY_AI_MISSING_DEPENDENCY_TEST_PATH"))
        )

        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["errors"], ["INVALID_PROJECT_PATH"])


    def test_ast_import_scan_ignores_comments_strings_and_maps_distributions(self):
        from core.functions.dependency.dependency_manager.dependency_manager import (
            DependencyManager,
        )

        manager = DependencyManager()
        manager.extract_from_code(
            '''
# import fake_comment_dependency
example = "import fake_string_dependency"
import os
import numpy as np
from PIL import Image
from yaml import safe_load
'''
        )
        manager.filter_dependencies()

        self.assertEqual(
            manager.dependencies,
            {"numpy", "Pillow", "PyYAML"},
        )

    def test_scan_excludes_local_modules_and_virtual_environment(self):
        from core.functions.dependency.dependency_manager.dependency_manager import (
            DependencyManager,
        )

        with tempfile.TemporaryDirectory() as project_path:
            package_path = Path(project_path, "my_local_package")
            package_path.mkdir()
            Path(package_path, "__init__.py").write_text("", encoding="utf-8")
            Path(project_path, "main.py").write_text(
                "from my_local_package.utils import run\nimport requests\n",
                encoding="utf-8",
            )

            venv_path = Path(project_path, ".venv", "site-packages")
            venv_path.mkdir(parents=True)
            Path(venv_path, "external_package.py").write_text(
                "import should_not_be_scanned\n",
                encoding="utf-8",
            )

            manager = DependencyManager()
            manager.scan_project(project_path)
            manager.filter_dependencies()

        self.assertEqual(manager.dependencies, {"requests"})


class BuildStageOwnershipTests(SimpleTestCase):
    def test_builder_stage_does_not_run_validation_or_debugging(self):
        from core.functions.services.project_service.v1.build_handler import run_builder

        builder = Mock()
        dependency_result = {
            "status": "success",
            "path": "projects/demo/requirements.txt",
            "dependencies": ["requests"],
            "added": ["requests"],
        }
        builder.build.return_value = {
            "total": 1,
            "success": ["manage.py"],
            "failed": [],
            "dependencies": dependency_result,
        }
        components = {
            "builder": builder,
            "generator": Mock(),
        }

        with (
            patch("core.functions.services.project_service.v1.build_handler.os.makedirs"),
            patch("core.functions.services.project_service.v1.build_handler.os.listdir", return_value=[]),
            patch("core.functions.services.project_service.v1.build_handler.os.path.isdir", return_value=False),
            patch("core.functions.services.project_service.v1.build_handler.os.path.exists", return_value=False),
        ):
            result = run_builder(
                components,
                {
                    "project_name": "demo",
                    "folders": [],
                    "files": ["manage.py"],
                },
                "Build a Django app",
                [],
                [],
                "request-1",
            )

        self.assertEqual(result["files"], ["manage.py"])
        self.assertEqual(result["dependencies"], dependency_result)
        builder.build.assert_called_once()
        self.assertNotIn("validator", components)
        self.assertNotIn("debugger", components)


class DebuggerValidationContractTests(SimpleTestCase):
    def test_invalid_validation_with_empty_errors_is_not_resolved(self):
        debugger = Mock()
        debugger.debug.return_value = {"diagnoses": [{"file": "app.py"}]}
        fixer = Mock()
        validator = Mock()
        validator.validate.return_value = {"valid": False, "errors": []}
        errors = []

        result = run_debugger(
            components={
                "debugger": debugger,
                "fixer": fixer,
                "validator": validator,
            },
            project_name="projects/demo",
            validation_result={
                "valid": False,
                "errors": ["Syntax error in app.py"],
            },
            context="project context",
            steps=[],
            errors=errors,
            request_id="request-1",
            job_id="job-1",
        )

        self.assertEqual(result, "FAILED")
        self.assertIn("DEBUG_VALIDATION_FAILED_WITHOUT_ERRORS", errors)



class ProjectFolderCreationTests(SimpleTestCase):
    def test_folder_creation_os_error_propagates_to_builder(self):
        from core.functions.builder.project_builder.v1.folder_handler import create_folders

        with tempfile.TemporaryDirectory() as project_path:
            with (
                patch(
                    "core.functions.builder.project_builder.v1.folder_handler.os.makedirs",
                    side_effect=PermissionError("permission denied"),
                ),
                self.assertRaises(PermissionError),
            ):
                create_folders(project_path, ["src"], request_id="request-1")


class ValidationResultContractTests(SimpleTestCase):
    def run_validation_with_result(self, validator_result):
        reviewer = Mock()
        reviewer.review.return_value = {"issues": []}
        validator = Mock()
        validator.validate.return_value = validator_result
        fixer = Mock()

        with tempfile.TemporaryDirectory() as project_path:
            Path(project_path, "app.py").write_text("value = 1\\n", encoding="utf-8")
            result = run_validation_and_fix(
                components={
                    "reviewer": reviewer,
                    "validator": validator,
                    "fixer": fixer,
                },
                project_name=project_path,
                review_result=None,
                prompt="Build an app",
                context="project context",
                steps=[],
                warnings=[],
                errors=[],
                request_id="request-1",
                job_id="job-1",
                files=["app.py"],
            )
        return result

    def test_non_boolean_valid_value_is_rejected(self):
        result = self.run_validation_with_result({
            "valid": "false",
            "errors": [],
        })

        self.assertFalse(result["valid"])
        self.assertEqual(result["errors"], ["INVALID_VALIDATOR_RESPONSE"])

    def test_non_list_errors_value_is_rejected(self):
        result = self.run_validation_with_result({
            "valid": True,
            "errors": "no errors",
        })

        self.assertFalse(result["valid"])
        self.assertEqual(result["errors"], ["INVALID_VALIDATOR_RESPONSE"])

    def test_valid_true_with_non_empty_errors_is_rejected(self):
        result = self.run_validation_with_result({
            "valid": True,
            "errors": ["Syntax error in app.py"],
        })

        self.assertFalse(result["valid"])
        self.assertEqual(result["errors"], ["INCONSISTENT_VALIDATOR_RESPONSE"])


class ProjectGenerationAcceptanceTests(SimpleTestCase):
    def run_generation(self, validation_result, dependency_result):
        from core.functions.services.project_service.v1.main import generate_project

        with (
            patch(
                "core.functions.services.project_service.v1.main.initialize_components",
                return_value={},
            ),
            patch(
                "core.functions.services.project_service.v1.main.run_planner",
                return_value={"project_name": "demo", "files": ["app.py"]},
            ),
            patch(
                "core.functions.services.project_service.v1.main.run_builder",
                return_value={
                    "project_name": "projects/demo",
                    "files": ["app.py"],
                    "context": "project context",
                    "dependencies": dependency_result,
                },
            ),
            patch(
                "core.functions.services.project_service.v1.main.run_validation_and_fix",
                return_value=validation_result,
            ),
            patch(
                "core.functions.services.project_service.v1.main.run_debugger",
                return_value="FAILED",
            ),
        ):
            return generate_project("Build a small app", request_id="request-1")

    def test_project_requires_explicit_boolean_validation_success(self):
        result = self.run_generation(
            {"valid": "true", "errors": []},
            {"status": "success", "path": None, "dependencies": [], "added": []},
        )

        self.assertEqual(result["status"], "failed")

    def test_project_fails_when_dependency_manifest_generation_failed(self):
        result = self.run_generation(
            {"valid": True, "errors": []},
            {"status": "failed", "errors": ["REQUIREMENTS_GENERATION_FAILED"]},
        )

        self.assertEqual(result["status"], "failed")
        self.assertIn("DEPENDENCY_MANIFEST_FAILED", result["errors"])

    def test_project_succeeds_only_with_valid_result_and_dependency_manifest(self):
        result = self.run_generation(
            {"valid": True, "errors": []},
            {"status": "success", "path": None, "dependencies": [], "added": []},
        )

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["files"], ["app.py"])


class BuilderFilePathNormalizationTests(SimpleTestCase):
    def test_rejects_parent_traversal_file_path(self):
        from core.functions.builder.project_builder.v1.file_handler import prepare_file_path

        path, rejected = prepare_file_path("../outside.py")

        self.assertTrue(rejected)
        self.assertIsNone(path)

    def test_rejects_windows_drive_and_unc_paths_on_any_platform(self):
        from core.functions.builder.project_builder.v1.file_handler import prepare_file_path

        for candidate in (r"C:\\outside.py", r"\\\\server\\share\\outside.py"):
            with self.subTest(candidate=candidate):
                path, rejected = prepare_file_path(candidate)

                self.assertTrue(rejected)
                self.assertIsNone(path)

    def test_normalizes_safe_windows_relative_separators(self):
        from core.functions.builder.project_builder.v1.file_handler import prepare_file_path

        path, rejected = prepare_file_path(r"src\\components\\app.py")

        self.assertFalse(rejected)
        self.assertEqual(path, os.path.normpath("src/components/app.py"))


class PlannerGoalDependencyNormalizationTests(SimpleTestCase):
    def test_numeric_goal_dependency_is_preserved_as_goal_name(self):
        from core.functions.agents.planner_agent.v3.goal_engine import GoalEngine
        from core.functions.agents.planner_agent.v7.context_builder import ContextBuilder

        user_input = "Create the backend then create the frontend"
        goal_data = GoalEngine().process(user_input)
        context = ContextBuilder().build(
            user_input=user_input,
            goal_data=goal_data,
            context={},
        )

        self.assertEqual(len(context["goals"]), 2)
        self.assertEqual(
            context["goals"][1]["depends_on"],
            [context["goals"][0]["goal"]],
        )

    def test_string_goal_dependencies_are_preserved_and_deduplicated(self):
        from core.functions.agents.planner_agent.v7.context_builder import ContextBuilder

        context = ContextBuilder().build(
            user_input="Build an application",
            goal_data={
                "multi_goal": True,
                "goals": [
                    {"goal": "backend"},
                    {
                        "goal": "frontend",
                        "depends_on": ["backend", "BACKEND", " "],
                    },
                ],
            },
            context={},
        )

        self.assertEqual(context["goals"][1]["depends_on"], ["backend"])

    def test_invalid_numeric_goal_dependency_is_ignored(self):
        from core.functions.agents.planner_agent.v7.context_builder import ContextBuilder

        context = ContextBuilder().build(
            user_input="Build an application",
            goal_data={
                "multi_goal": True,
                "goals": [
                    {"goal": "backend", "depends_on": [0, 99, True]},
                    {"goal": "frontend", "depends_on": [99]},
                ],
            },
            context={},
        )

        self.assertEqual(context["goals"][0]["depends_on"], [])
        self.assertEqual(context["goals"][1]["depends_on"], [])


class PlannerPerGoalGraphIsolationTests(SimpleTestCase):
    def test_each_goal_builds_a_graph_only_from_its_own_tasks(self):
        from core.functions.agents.planner_agent.v7.orchestration_engine import (
            OrchestrationEngine,
        )

        engine = OrchestrationEngine.__new__(OrchestrationEngine)
        engine.multi_goal_connector = Mock()
        engine.task_graph_builder = Mock()

        backend_graph = object()
        frontend_graph = object()
        engine.task_graph_builder.build.side_effect = [
            backend_graph,
            frontend_graph,
        ]
        engine.multi_goal_connector.get_tasks_for_goal.side_effect = [
            ["backend models", "backend API"],
            ["frontend screens"],
        ]

        first = engine._build_goal_task_graph({"goal": "backend"})
        second = engine._build_goal_task_graph({"goal": "frontend"})

        self.assertIs(first, backend_graph)
        self.assertIs(second, frontend_graph)
        self.assertEqual(
            engine.task_graph_builder.build.call_args_list[0].args[0],
            ["backend models", "backend API"],
        )
        self.assertEqual(
            engine.task_graph_builder.build.call_args_list[1].args[0],
            ["frontend screens"],
        )

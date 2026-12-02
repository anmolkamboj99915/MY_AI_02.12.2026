# MY_AI Project Flow Audit — Working Status

Repository: `anmolkamboj99915/MY_AI_02.12.2026`  
Base branch: `main` (not modified)  
Working branch: `audit/dashboard-django-entry`  
Dashboard route: `/project-audit/`  
Last updated: 2026-12-02

## Current checkpoint

| Stage | Scope | Status | Evidence / remaining work |
|---|---|---|---|
| 1 | User entry / API route | Traced; security review open | Route chain is recorded below. No frontend UI is present in the canonical `webapp` tree. Authentication and rate limiting are not enforced at the generation endpoint; intended access policy must be decided. |
| 2 | Request validation and normalization | Implemented; CI verified | Exact JSON media type, JSON object and non-blank string prompt are enforced; 405 responses include `Allow`. Thirteen request/HTTP contract tests are present. |
| 3 | Job creation and lifecycle | Failure/result safeguards implemented; targeted CI tests pass | Dispatch/initialization failures now mark jobs failed; only explicit generation success completes. Status/result tests are present. In-memory persistence, ownership, retention and transition policy remain open. |
| 4 | Background dispatch / orchestration | Architecture reviewed; redesign pending | One daemon thread is created per request. No bounded worker pool, durable queue, backpressure or cancellation. Do not select a replacement until deployment/persistence requirements are agreed. |
| 5 | Component initialization | Partial review complete | Constructors and required component map inspected. `FixerAgent` import fallback to `None` causes initialization to raise rather than silently continuing; validate method availability/constructor contracts next. |
| 6 | LLM provider routing/configuration | Provider config and retry fixes implemented; CI tests pass | `.env` is optional, environment values take precedence, and OpenAI is not required when OpenRouter/Mistral is configured. Retry order now uses only configured providers. OpenRouter-only initialization and mocked fallback tests are present; no live provider call performed. |
| 7 | Planner | Partial review complete | `PlannerAgent.create_plan()` validates project_name and non-empty files list; orchestration merges per-goal results and falls back to base planner. Full schema/graph quality and multi-goal conflict handling still need audit. |
| 8 | Code generation / builder writes | File, folder, context and stage-ownership fixes implemented; path hardening awaiting CI | `run_builder()` rejects malformed/duplicate file and folder entries, rejects traversal/absolute folder paths, records skipped paths as failures and propagates filesystem folder-creation errors. `prepare_file_path()` rejects drive/UNC/traversal paths cross-platform and normalizes safe backslashes. CodeGenerator v7 preserves planner context. Validation/debugging runs once in the service layer. |
| 9 | Dependency resolution | Manifest merge/scanner improvements implemented; CI tests pass; runtime install remains open | Existing pinned requirements are preserved; AST extraction ignores comments/strings, maps common import names and filters stdlib, local modules and virtualenv directories. Structured manifest status reaches the generation response. Packages are not installed or runtime-verified. |
| 10 | Static/structural validation | Response contract hardened; CI tests pass | ProjectValidator checks Python syntax, Django structure and `manage.py check` for detected Django projects. Service now requires boolean `valid`, list-valued string errors and consistent valid/errors fields. Generated-project test-suite execution remains outside the acceptance gate. |
| 11 | Debugger/fixer | Controller and fixer contracts repaired; CI tests pass; sandbox review remains open | Active controller exposes the diagnosis `debug()` adapter; fixer context uses the correct named parameter. Builder-side duplicate validation/debugging was removed. Continue auditing repair result handling, test-runner integration and sandbox limits. |
| 12 | Reviewer | Fail-closed/parser fixes implemented; CI tests pass | Nested reviewer JSON parsing corrected; empty/malformed LLM responses and incomplete file inputs fail closed; actual generated file list is used for initial/post-fix review. |
| 13 | Final validation/acceptance | Strict validation + dependency gates CI-tested; broader E2E remains open | Success requires explicit `valid is True` and dependency manifest status success. Malformed validator results and manifest failures cannot return a success status. Generated-project tests, package installation and artifact delivery still need an E2E acceptance path. |
| 14 | Artifact delivery/status response | File inventory added; download route open | Generation result now returns the successfully written file list and project path; the status API carries this result. No scoped download/list endpoint exists yet. Do not expose one until job ownership/auth is implemented. |
| 15 | E2E/production readiness | Partial CI only | 64 unit/smoke tests and Django system check pass on last completed run; full prompt-to-artifact E2E, real provider, isolated dependency install/test, and deployment readiness remain open. |

## Stage 1 — verified route chain

```text
webapp/webapp/urls.py
  /api/generate/
    -> webapp/apps/generator/urls.py
      /generate/
        -> webapp/apps/generator/views/views.py
          -> webapp/apps/generator/views/v1/generate_view.py
```

The canonical Django project is `webapp/`, not the archived `webapp - Copy/` snapshot. The current repository's `webapp` is a Django API backend; no frontend entry point was found in this application tree.

### Stage 1 finding

- CI follow-up: `GeneratorConfig.name` initially used `webapp.apps.generator` while the project imports apps from the `webapp/` base directory as `apps.generator`. Fixed to `apps.generator`. The apps root also lacked `webapp/apps/__init__.py`, which caused unittest discovery to treat `apps` as a namespace package with no `__file__`; an empty package initializer was added. Latest GitHub Actions run `46863002591` completed successfully on commit `41fd2211567bf61eac4e289a8d7f2a7d41f9f1d2`: `python manage.py check` passed and all 50 tests passed (`Ran 50 tests ... OK`). Dashboard and status updates were included in this run.

- **P1 — generation endpoint has no authentication or throttling gate.** The URL routes directly to a plain Django view. `AuthenticationMiddleware` attaches the user to the request but does not require login. The endpoint does not declare a permission check or request-rate throttle. If exposed publicly, anonymous requests can create generation jobs and consume model resources. Do not add an auth scheme until the intended public/private access policy is confirmed.
- **P2 — raw prompt content was written to application logs.** Fixed on this branch: `generate_view.py` now logs only the request ID and prompt length. A regression test checks that the raw prompt is not present in the logging calls. Other downstream log sites will be checked during the agent/service stages.

## Stage 2 — request validation

Files reviewed:

- `webapp/apps/generator/views/v1/generate_view.py`
- `webapp/apps/generator/views/v1/utils.py`
- `webapp/core/main_course/tasks/v1/main.py`

Finding fixed on this branch:

- `validate_prompt()` previously called `body.get()` without checking that the decoded JSON value was an object. Arrays, strings, numbers or null could trigger an exception and return HTTP 500.
- It also accepted truthy non-string prompt values. `run_generation_job()` requires `prompt` to be a string, so invalid values could be accepted by the API and fail in the background worker.
- Whitespace-only prompt strings were accepted even though they contain no usable prompt.

The validator now requires a JSON object and a non-empty string prompt. A valid prompt is returned unchanged; this avoids modifying user-entered text. Existing “Prompt is required” behavior is retained for missing, null and blank prompts.

Regression tests added in `webapp/apps/generator/tests.py` cover request validation, prompt log redaction, dispatch success/failure, job-status responses, success/failure result contracts, reviewer gates, debugger/fixer argument binding and OpenRouter-only initialization. A dashboard route smoke test was added in `webapp/apps/health/tests.py` (64 test methods across these files: 63 generator tests and 1 dashboard route test).

**Validation status:** GitHub Actions ran with Python 3.12 and dependencies from `webapp/requirements.txt`. `python manage.py check` passed with no issues, and `python manage.py test apps.generator apps.health --verbosity 2` passed all 61 tests in the last completed CI run; three additional path-normalization tests have since been added and are awaiting CI. The first CI runs exposed and helped fix `GeneratorConfig.name`, the missing `webapp/apps/__init__.py`, and test-fixture issues. Latest successful run before cross-platform file-path hardening: `46865152329` on commit `dab6931c5349cfa0cd2508cde6dfff240117c781`; CI log confirms `Ran 61 tests ... OK`. New CI run is pending for the latest sanitizer/tests.

## Stage 3 — initial lifecycle observations

- `generate_view.py` creates a job before starting the thread.
- `job_initializer.py` calls `JobManager.create_job()` again. `JobManager.create_job()` detects an existing ID and returns the existing job rather than resetting it, so this is redundant and logs a warning but is not currently a state-reset defect.
- `job_manager/v1/store.py` stores jobs in the process-local `JOBS = {}` dictionary. State is not durable across restarts and is not shared between worker processes.
- The view dispatches one daemon thread per request. There is no bounded worker pool, queue, backpressure or cancellation API; concurrent requests can create concurrent threads. Process shutdown can interrupt work.
- Job status lookup has no user/owner check. The status endpoint returns the job record for any supplied ID found in the process store; the record does not contain an owner/user ID. UUID job IDs reduce guessing risk but do not provide authorization if a job ID is exposed.
- The `JOBS` dictionary has no expiry or cleanup path in the inspected store; completed/failed records remain resident until process restart, so memory use can grow with job volume.
- `update_job_data()` accepts arbitrary truthy status values, and completion/failure operations do not enforce a terminal-state transition policy. Review every status update call site before deciding the state machine.
- A thread-start exception occurred after the pending job was created. This branch now calls `JobManager.fail_job()` before returning the existing HTTP 500 response.
- `run_generation_job()` originally called `ensure_and_start_job()` outside its execution exception handler. If initialization raised, the thread could exit while the job remained pending. This branch now catches initialization failures, marks the job failed and re-raises; a targeted test was added.
- `generate_project()` returns an explicit `success` or `failed` status. `job_executor.py` now treats only a dictionary with `status='success'` as completion; failed, unknown-status and non-dictionary results mark the job failed. The task wrapper no longer logs a returned failure as a successful completion.
- Regression coverage now includes dispatch success/failure, initialization failure, job-status HTTP behavior, prompt-log redaction, and explicit generation-result acceptance.




## Stage 7–10 — planner, builder and dependency findings

- Planner package exports the active wrapper `PlannerAgent`; `run_planner()` requires a dict result with a non-empty `project_name` and non-empty `files` list. The wrapper tries orchestration first and falls back to the base planner if the merged result is unusable. Remaining review items: goal graph validity, path conflicts across goals, duplicate dependencies, and complete plan schema validation.
- `run_builder()` previously filtered malformed plan file entries silently and kept building the remaining paths. It now rejects any malformed entry and duplicate normalized path before calling `ProjectBuilder.build()`.
- Validation/debugging previously ran inside `build_handler` and then again in `project_service.main`. The builder stage now performs only file generation and dependency-manifest work; the service owns review, validation and final debugging. A regression test checks that the build stage does not require or invoke validator/debugger components.
- `ProjectBuilder.build()` previously continued when `prepare_file_path()` rejected a path, so a partial output could omit a requested file without showing a failure. It now adds the rejected path to `failed_files` and `failure_reasons`.
- `build_handler` now validates folder plans as a list, rejects blank/invalid, absolute, traversal and duplicate paths before directory allocation. `create_folders()` now raises on invalid/unsafe entries and filesystem creation failures rather than logging and continuing. Four folder-plan regression tests cover traversal, absolute paths, duplicates and OS creation failure; three additional tests cover file-path traversal/drive/UNC rejection and safe backslash normalization. The file-path tests are awaiting the next CI run.
- `ProjectBuilder.build()` passes `str(plan)` into `generate_code_for_file()`. CodeGenerator v7 previously dropped every non-dict `project_context` to `{}`. It now wraps non-empty strings as `{"project_context": context}`; a regression test checks that the plan text survives `_enrich_context()`.
- `ProjectBuilder.build()` calls `DependencyManager.process(project_name)`. The dependency manager now parses imports with `ast`, skips standard-library and root-local modules, excludes virtualenv/node_modules folders, maps common import names to distribution names, merges discovered dependencies into existing requirements, and returns a structured status. `ProjectBuilder` attaches that status to its build summary; `build_handler` and `project_service.main` propagate it to the generation result and add a warning when packages have not been installed. It still does not install packages or run an environment/import verification. Some import-to-distribution names remain unmapped and AST-invalid files are skipped; no automatic package installation was introduced.

## Stage 5–6 — component initialization and LLM provider configuration

Active call path confirmed: `init_handler.initialize_components()` creates `LLMClient`; `core/main_course/llm/llm.py` exports the v1 client; its provider manager imports `v1/utils.py`, which reads `v1/config.py`.

Confirmed and fixed on this branch:
- `config.py` no longer requires a `.env` file to exist before importing. Deployments may supply provider keys through environment variables.
- `load_dotenv(..., override=False)` preserves environment variables supplied by the process instead of allowing `.env` to overwrite them.
- Removed the unconditional `OPENAI_API_KEY` requirement from both `config.py` and `utils.py`. Existing `setup_providers()` remains responsible for requiring at least one configured supported provider.
- `retry_handler.call_with_retry()` previously tried a hard-coded list of all providers, even when some were not configured. It now retries only the current `LLMClient.providers` list, preserving its configured priority order. Tests cover OpenRouter-to-Mistral fallback and confirm an OpenRouter-only client does not attempt OpenAI/Mistral.
- `LLMClient` supports `openai_client=None` when only OpenRouter or Mistral is configured; an OpenRouter-only initialization regression test was added. The test mocks provider health-check; it does not perform a live network call.

Still open: all component constructor/method contracts, provider-specific model settings, response normalization/error semantics, and downstream log redaction. Provider config/retry regression tests passed in CI; no live provider call was performed.

## Stage 12–13 — reviewer and acceptance repairs

Confirmed against the active package exports:

- The FixerAgent imported by init_handler.py is the unified top-level wrapper in fixer_agent/fixer_agent.py; its fix() signature accepts file_loader, file_writer and project_context. The earlier suspected fixer-signature mismatch was a false positive caused by comparing the caller with the legacy v1 class. No fixer signature change was made.
- ReviewerAgent.review(files, project_context, request_id) requires a list. The previous refresh call passed project_name (a string), which the agent converted to an empty list.
- The old reviewer parser used a non-greedy brace regex; nested issue JSON could be truncated at an inner closing brace. Parse failures and empty LLM responses could become an empty issue list.
- run_reviewer() previously returned an empty issue list for missing components, exceptions and invalid results. It now returns explicit status=failed for missing/incomplete files, read failures, reviewer exceptions and malformed response contracts. A clean review is only status=success with a parsed issues list.
- validation_handler.py now owns initial and post-fix review, passes the actual generated file list, and blocks success on unresolved reviewer issues. The duplicate initial reviewer call in project_service/v1/main.py was removed.
- The debugger's fixer call also had a positional-argument mismatch: context was bound to the active FixerAgent wrapper's file_loader parameter. It now passes project_context=context explicitly, with a caller-contract test.
- The active DebuggerAgent controller exposed analyze() but lacked the debug() method called by project_service/debug_handler.py. It now exposes debug() by delegating to its existing self.v1.debug() method; a contract test verifies the signature and diagnoses result.
- `run_debugger()` previously returned `RESOLVED` whenever the post-fix validator had an empty `errors` list, without checking its `valid` flag. It now requires a boolean `valid` and list-valued `errors`, accepts only `valid=true` with no errors, and rejects contradictory/invalid results. The regression test passed in CI.
- `run_validation_and_fix()` previously treated non-boolean truthy `valid` values as true and converted non-list `errors` into an empty list. It now requires a strict boolean, a list of non-empty string errors, and rejects `valid=true` with any errors.
- `generate_project()` previously could still return success when dependency manifest generation failed (it only added a warning). Final acceptance now requires both `validation_result.valid is True` and `dependency_result.status == 'success'`. Tests cover malformed validation values, dependency failure and valid success.
- Tests cover request validation, job lifecycle, reviewer/parser/fail-closed behavior, debugger/fixer contracts, provider configuration/retry, builder file/folder path validation and dependency manifest handling.

Runtime validation for the targeted Django suite is confirmed in GitHub Actions: all 50 tests passed. Full project end-to-end generation with a live LLM provider, real package installation and isolated generated-code execution has not yet been run. The service response now includes the successful file inventory with the project path, but no scoped file download/list endpoint exists.

## Local verification commands

Run from the repository's `webapp` directory after checking out this branch:

```powershell
python manage.py check
python manage.py test apps.generator apps.health
```

## Next audit target

Next audit target: complete Stage 5 component constructor/method contracts, Stage 7 planner graph/path conflict validation, Stage 10 validator acceptance coverage, then Stage 14 artifact delivery and E2E/production readiness. Stage 3–4 architecture risks (job ownership, state transitions, retention, daemon threads and durable queue) remain open and require deployment/access-policy decisions. Do not replace the store/queue or add endpoint authentication without those requirements.
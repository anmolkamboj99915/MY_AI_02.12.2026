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
| 2 | Request validation and normalization | Fix implemented; runtime tests pending | Exact JSON media type, JSON object and non-blank string prompt are enforced; 405 responses include `Allow`. Thirteen request/HTTP contract tests are present. |
| 3 | Job creation and lifecycle | In progress; failure/result gates added | Dispatch/initialization failures now mark jobs failed; only explicit generation success completes. Status/result tests are present. In-memory persistence, ownership, retention and transition policy remain open. |
| 4 | Background dispatch / orchestration | Architecture reviewed; redesign pending | One daemon thread is created per request. No bounded worker pool, durable queue, backpressure or cancellation. Do not select a replacement until deployment/persistence requirements are agreed. |
| 5 | Component initialization | Partial review complete | Constructors and required component map inspected. `FixerAgent` import fallback to `None` causes initialization to raise rather than silently continuing; validate method availability/constructor contracts next. |
| 6 | LLM provider routing/configuration | Provider config and retry fixes implemented; runtime tests pending | `.env` is optional, environment values take precedence, and OpenAI is not required when OpenRouter/Mistral is configured. Retry order now uses only configured providers. OpenRouter-only initialization and mocked fallback tests are present; no live provider call performed. |
| 7 | Planner | Partial review complete | `PlannerAgent.create_plan()` validates project_name and non-empty files list; orchestration merges per-goal results and falls back to base planner. Full schema/graph quality and multi-goal conflict handling still need audit. |
| 8 | Code generation / builder writes | File-list and context fixes implemented; runtime tests pending | `run_builder()` rejects malformed/duplicate entries, builder accounts for skipped paths as failures, and CodeGenerator v7 now preserves the string plan context that ProjectBuilder passes. Continue checking path safety, partial writes and output inventory. |
| 9 | Dependency resolution | Open finding | DependencyManager scans Python imports and writes `requirements.txt`; it does not install packages or return a structured success/failure result. Import-name accuracy, standard-library/local-module filtering and preservation of existing pinned requirements need review. |
| 10 | Static/structural validation | Partial review complete | ProjectValidator checks Python syntax, Django structure and `manage.py check` for detected Django projects. It is not a full runtime or project test-suite acceptance gate. |
| 11 | Debugger/fixer | Two caller contracts repaired; runtime tests pending | Debugger fixer context now uses the named project_context parameter; active controller now exposes debug() by delegating to its legacy diagnosis engine. Continue auditing repair result handling and sandbox limits. |
| 12 | Reviewer | Fail-closed/parser fixes implemented; runtime tests pending | Nested reviewer JSON parsing corrected; empty/malformed LLM responses and incomplete file inputs fail closed; actual generated file list is used for initial/post-fix review. |
| 13 | Final validation/acceptance | Reviewer blocker gate tightened; runtime tests pending | Unresolved reviewer issues now return `valid=false`, including after repair. Independent test/dependency/artifact acceptance still needs audit. |
| 14–15 | Artifact delivery and E2E/production readiness | Not yet audited | Continue after earlier stages are verified. |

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

Regression tests added in `webapp/apps/generator/tests.py` cover request validation, prompt log redaction, dispatch success/failure, job-status responses, success/failure result contracts, reviewer gates, debugger/fixer argument binding and OpenRouter-only initialization. A dashboard route smoke test was added in `webapp/apps/health/tests.py` (44 test methods across these files: 43 generator tests and 1 dashboard route test).

**Validation status:** source and route/template wiring were statically inspected. Django is not installed in the current execution environment, so `manage.py check` and the Django test suite have not been executed. Do not mark Stage 2 verified until they pass in a Django-enabled environment.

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
- `ProjectBuilder.build()` previously continued when `prepare_file_path()` rejected a path, so a partial output could omit a requested file without showing a failure. It now adds the rejected path to `failed_files` and `failure_reasons`.
- `ProjectBuilder.build()` passes `str(plan)` into `generate_code_for_file()`. CodeGenerator v7 previously dropped every non-dict `project_context` to `{}`. It now wraps non-empty strings as `{"project_context": context}`; a regression test checks that the plan text survives `_enrich_context()`.
- `ProjectBuilder.build()` calls `DependencyManager.process(project_name)`. The current dependency manager scans only Python source imports and writes a requirements file. It does not install packages or perform a post-install import check; `process()` returns no structured status. Its regex-based extraction may mistake local modules/comments for pip distributions and may overwrite an existing pinned requirements file. These remain open; no package installation or automatic dependency execution was introduced.

## Stage 5–6 — component initialization and LLM provider configuration

Active call path confirmed: `init_handler.initialize_components()` creates `LLMClient`; `core/main_course/llm/llm.py` exports the v1 client; its provider manager imports `v1/utils.py`, which reads `v1/config.py`.

Confirmed and fixed on this branch:
- `config.py` no longer requires a `.env` file to exist before importing. Deployments may supply provider keys through environment variables.
- `load_dotenv(..., override=False)` preserves environment variables supplied by the process instead of allowing `.env` to overwrite them.
- Removed the unconditional `OPENAI_API_KEY` requirement from both `config.py` and `utils.py`. Existing `setup_providers()` remains responsible for requiring at least one configured supported provider.
- `retry_handler.call_with_retry()` previously tried a hard-coded list of all providers, even when some were not configured. It now retries only the current `LLMClient.providers` list, preserving its configured priority order. Tests cover OpenRouter-to-Mistral fallback and confirm an OpenRouter-only client does not attempt OpenAI/Mistral.
- `LLMClient` supports `openai_client=None` when only OpenRouter or Mistral is configured; an OpenRouter-only initialization regression test was added. The test mocks provider health-check; it does not perform a live network call.

Not yet audited: all component constructors/method contracts, provider-specific model settings, response normalization/retry semantics, provider errors and downstream log redaction.

## Stage 12–13 — reviewer and acceptance repairs

Confirmed against the active package exports:

- The FixerAgent imported by init_handler.py is the unified top-level wrapper in fixer_agent/fixer_agent.py; its fix() signature accepts file_loader, file_writer and project_context. The earlier suspected fixer-signature mismatch was a false positive caused by comparing the caller with the legacy v1 class. No fixer signature change was made.
- ReviewerAgent.review(files, project_context, request_id) requires a list. The previous refresh call passed project_name (a string), which the agent converted to an empty list.
- The old reviewer parser used a non-greedy brace regex; nested issue JSON could be truncated at an inner closing brace. Parse failures and empty LLM responses could become an empty issue list.
- run_reviewer() previously returned an empty issue list for missing components, exceptions and invalid results. It now returns explicit status=failed for missing/incomplete files, read failures, reviewer exceptions and malformed response contracts. A clean review is only status=success with a parsed issues list.
- validation_handler.py now owns initial and post-fix review, passes the actual generated file list, and blocks success on unresolved reviewer issues. The duplicate initial reviewer call in project_service/v1/main.py was removed.
- The debugger's fixer call also had a positional-argument mismatch: context was bound to the active FixerAgent wrapper's file_loader parameter. It now passes project_context=context explicitly, with a caller-contract test.
- The active DebuggerAgent controller exposed analyze() but lacked the debug() method called by project_service/debug_handler.py. It now exposes debug() by delegating to its existing self.v1.debug() method; a contract test verifies the signature and diagnoses result.
- Tests cover nested JSON, valid-empty JSON, malformed JSON, reviewer failures, incomplete file input, clean review, initial reviewer blockers, post-fix reviewer blockers, debugger/fixer argument binding, active debugger adapter, OpenRouter-only provider initialization and configured-provider retry/fallback.

Runtime validation is pending. The Django test suite must be executed locally before marking these fixes verified.

## Local verification commands

Run from the repository's `webapp` directory after checking out this branch:

```powershell
python manage.py check
python manage.py test apps.generator apps.health
```

## Next audit target

Complete Stage 3 by tracing all status-update call sites and agreeing the lifecycle state machine, ownership policy and retention policy. Then review Stage 4 worker concurrency, queue/backpressure and restart recovery. The in-memory store and daemon-thread architecture remain unresolved; do not replace them with a queue or database store without confirming the intended deployment and persistence requirements.
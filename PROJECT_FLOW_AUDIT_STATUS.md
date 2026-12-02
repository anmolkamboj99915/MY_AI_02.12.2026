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
| 2 | Request validation and normalization | Fix implemented; runtime tests pending | Prompt validator now rejects non-object JSON, non-string prompts, and whitespace-only prompts. Eleven request-validation tests were added. Django tests have not been run in this execution environment. |
| 3 | Job creation and lifecycle | In progress; dispatch and result-gate fixes added | Worker-start exceptions now mark the job failed. Only an explicit `status='success'` generation result can complete a job; failed/unknown/non-dictionary results fail. Job-status and result-contract tests were added. Runtime execution remains pending. |
| 4–15 | Downstream generation flow | Not started in this pass | Validate each stage against current source before making changes. |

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

Regression tests added in `webapp/apps/generator/tests.py` cover request validation, prompt log redaction, dispatch success/failure, job-status responses, and success/failure result contracts. A dashboard route smoke test was added in `webapp/apps/health/tests.py` (23 test methods across these files).

**Validation status:** source and route/template wiring were statically inspected. Django is not installed in the current execution environment, so `manage.py check` and the Django test suite have not been executed. Do not mark Stage 2 verified until they pass in a Django-enabled environment.

## Stage 3 — initial lifecycle observations

- `generate_view.py` creates a job before starting the thread.
- `job_initializer.py` calls `JobManager.create_job()` again. `JobManager.create_job()` detects an existing ID and returns the existing job rather than resetting it, so this is redundant and logs a warning but is not currently a state-reset defect.
- `job_manager/v1/store.py` stores jobs in the process-local `JOBS = {}` dictionary. State is not durable across restarts and is not shared between worker processes.
- The view dispatches a daemon thread. Process shutdown can interrupt work; durable retry, cancellation and backpressure are not provided by this mechanism.
- A thread-start exception occurred after the pending job was created. This branch now calls `JobManager.fail_job()` before returning the existing HTTP 500 response.
- `run_generation_job()` originally called `ensure_and_start_job()` outside its execution exception handler. If initialization raised, the thread could exit while the job remained pending. This branch now catches initialization failures, marks the job failed and re-raises; a targeted test was added.
- `generate_project()` returns an explicit `success` or `failed` status. `job_executor.py` now treats only a dictionary with `status='success'` as completion; failed, unknown-status and non-dictionary results mark the job failed. The task wrapper no longer logs a returned failure as a successful completion.
- Regression coverage now includes dispatch success/failure, initialization failure, job-status HTTP behavior, prompt-log redaction, and explicit generation-result acceptance.

## Local verification commands

Run from the repository's `webapp` directory after checking out this branch:

```powershell
python manage.py check
python manage.py test apps.generator apps.health
```

## Next audit target

Complete Stage 3 by tracing job-state transitions, ownership/access to status records, stale-job cleanup and worker crash behavior. Then review Stage 4 dispatch/concurrency limits. The in-memory store and daemon-thread architecture remain unresolved; do not replace them with a queue or database store without confirming the intended deployment and persistence requirements.
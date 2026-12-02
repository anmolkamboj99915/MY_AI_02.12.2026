import time

from core.functions.logging.logger.logger import log_info, log_error

from .init_handler import initialize_components
from .plan_handler import run_planner
from .build_handler import run_builder
from .validation_handler import run_validation_and_fix
from .debug_handler import run_debugger


def generate_project(prompt, request_id=None, job_id=None):

    start_time = time.time()
    steps, errors, warnings = [], [], []

    log_info(
        "Project generation started",
        request_id=request_id,
        job_id=job_id
    )

    # ================= INIT =================
    try:
        components = initialize_components(request_id)
    except Exception as e:
        log_error("Component initialization failed", request_id=request_id, job_id=job_id, exc=e)
        return {"status": "failed", "errors": [str(e)]}

    # ================= PLANNER =================
    try:
        plan = run_planner(components, prompt, steps, errors, request_id)
    except Exception as e:
        log_error("Planner failed", request_id=request_id, job_id=job_id, exc=e)
        return {"status": "failed", "errors": [str(e)]}

    if not isinstance(plan, dict):
        log_error("Invalid plan", request_id=request_id, job_id=job_id)
        return {"status": "failed", "errors": ["Invalid plan"]}

    # ================= BUILDER =================
    try:
        build_result = run_builder(components, plan, prompt, steps, errors, request_id)
    except Exception as e:
        log_error("Builder failed", request_id=request_id, job_id=job_id, exc=e)
        return {"status": "failed", "errors": [str(e)]}

    if not isinstance(build_result, dict):
        log_error("Invalid build result", request_id=request_id, job_id=job_id)
        return {"status": "failed", "errors": ["Invalid build result"]}

    project_name = build_result.get("project_name")

    if not project_name:
        log_error("Missing project_name from build result", request_id=request_id, job_id=job_id)
        return {"status": "failed", "errors": ["Missing project name"]}

    files = build_result.get("files", [])
    project_context = build_result.get("context", "")
    dependency_result = build_result.get("dependencies", {
        "status": "unknown",
        "errors": ["DEPENDENCY_RESULT_MISSING"],
    })

    dependency_success = (
        isinstance(dependency_result, dict)
        and dependency_result.get("status") == "success"
    )

    if not dependency_success:
        warnings.append("Dependency manifest generation failed or returned no status.")
        errors.append("DEPENDENCY_MANIFEST_FAILED")
    elif dependency_result.get("path") and dependency_result.get("dependencies"):
        warnings.append(
            "Dependency manifest prepared; packages were not installed or runtime-verified."
        )

    # Reviewer execution and refresh are owned by validation_handler.
    # ================= VALIDATE + FIX LOOP =================
    validation_result = run_validation_and_fix(
        components,
        project_name,
        None,
        prompt,
        project_context,
        steps,
        warnings,
        errors,
        request_id,
        job_id,
        files=files
    )

    if not isinstance(validation_result, dict):
        validation_result = {"valid": False, "errors": ["Invalid validation result"]}

    # ================= DEBUG (FINAL ATTEMPT) =================
    if validation_result.get("valid") is not True:

        debug_success = run_debugger(
            components,
            project_name,
            validation_result,
            project_context,
            steps,
            errors,
            request_id,
            job_id
        )

        if debug_success == "RESOLVED":
            validation_result = run_validation_and_fix(
                components,
                project_name,
                None,
                prompt,
                project_context,
                steps,
                warnings,
                errors,
                request_id,
                job_id,
                files=files
            )

    # ================= FINAL RESULT =================
    duration = round(time.time() - start_time, 2)

    if (
        isinstance(validation_result, dict)
        and validation_result.get("valid") is True
        and dependency_success
    ):
        log_info(
            f"Project generation SUCCESS → {project_name} ({duration}s)",
            request_id=request_id,
            job_id=job_id
        )
        return {
            "status": "success",
            "project_name": project_name,
            "files": files,
            "steps": steps,
            "warnings": warnings,
            "errors": errors,
            "duration": duration,
            "dependencies": dependency_result,
        }

    log_error(
        f"Project generation FAILED → {project_name} ({duration}s)",
        request_id=request_id,
        job_id=job_id
    )

    return {
        "status": "failed",
        "project_name": project_name,
        "files": files,
        "steps": steps,
        "warnings": warnings,
        "errors": errors,
        "duration": duration,
        "dependencies": dependency_result,
    }
    

if __name__ == "__main__":
    result = generate_project(
        prompt="Create a Django blog website",
        request_id="test_001"
    )

    print(result)
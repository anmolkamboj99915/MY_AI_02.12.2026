import os

from core.functions.logging.logger.logger import log_error
from .debug_handler import run_debugger


def run_builder(components, plan, prompt, steps, errors, request_id=None):

    steps.append("builder")

    if not isinstance(plan, dict):
        log_error("Invalid plan provided", request_id=request_id)
        errors.append("INVALID_PLAN")
        return None

    required = ["builder", "generator", "validator"]
    for key in required:
        if key not in components:
            log_error(f"Missing component → {key}", request_id=request_id)
            errors.append(f"MISSING_{key.upper()}")
            return None

    BASE_PROJECT_DIR = "projects"
    os.makedirs(BASE_PROJECT_DIR, exist_ok=True)

    raw_name = str(plan.get("project_name", "generated_project"))
    safe_name = "".join(c for c in raw_name if c.isalnum() or c in ("_", "-"))
    safe_name = safe_name or "project"

    existing = [
        d for d in os.listdir(BASE_PROJECT_DIR)
        if os.path.isdir(os.path.join(BASE_PROJECT_DIR, d)) and d.startswith("project_")
    ]

    project_number = len(existing) + 1

    while os.path.exists(os.path.join(BASE_PROJECT_DIR, f"project_{project_number}_{safe_name}")):
        project_number += 1

    project_name = os.path.join(BASE_PROJECT_DIR, f"project_{project_number}_{safe_name}")

    folders = plan.get("folders", []) or []

    raw_files = plan.get("files")
    if not isinstance(raw_files, list) or not raw_files:
        log_error("Plan contains no files to build", request_id=request_id)
        errors.append("PLAN_HAS_NO_FILES")
        return None

    files = []
    seen_paths = set()
    invalid_entries = []
    duplicate_paths = []

    for index, file_entry in enumerate(raw_files):
        file_path = (
            file_entry.get("path")
            if isinstance(file_entry, dict)
            else file_entry
        )

        if not isinstance(file_path, str) or not file_path.strip():
            invalid_entries.append(index)
            continue

        normalized_path = os.path.normpath(file_path.strip().replace("\\", "/")).lower()
        if normalized_path in seen_paths:
            duplicate_paths.append(file_path)
            continue

        seen_paths.add(normalized_path)
        files.append(file_path.strip())

    if invalid_entries:
        log_error(
            f"Plan contains invalid file entries at indexes {invalid_entries}",
            request_id=request_id
        )
        errors.append("PLAN_HAS_INVALID_FILE_ENTRIES")
        return None

    if duplicate_paths:
        log_error(
            f"Plan contains duplicate file paths: {duplicate_paths}",
            request_id=request_id
        )
        errors.append("PLAN_HAS_DUPLICATE_FILE_PATHS")
        return None

    if not files:
        log_error("Plan contains no valid files to build", request_id=request_id)
        errors.append("PLAN_HAS_NO_FILES")
        return None

    # ================= BUILD =================
    try:
        build_summary = components["builder"].build(
            project_name,
            folders,
            files,
            components["generator"],
            prompt,
            project_context=str(plan)
        )
    except Exception as e:
        log_error("Builder execution failed", exc=e, request_id=request_id)
        errors.append(str(e))
        return None

    if not isinstance(build_summary, dict):
        log_error("Builder returned invalid summary", request_id=request_id)
        errors.append("INVALID_BUILD_SUMMARY")
        return None

    if build_summary.get("total", 0) <= 0:
        log_error("Builder produced no files", request_id=request_id)
        errors.append("NO_FILES_BUILT")
        return None

    failed_files = build_summary.get("failed", [])
    success_files = build_summary.get("success", [])

    if failed_files:
        log_error("One or more files failed during build", request_id=request_id)
        errors.append("BUILD_FAILED_FILES")
        return None

    # ================= VALIDATE =================
    try:
        validation_result = components["validator"].validate(project_name)
    except Exception as e:
        log_error("Validation failed", exc=e, request_id=request_id)
        errors.append(str(e))
        return None

    if isinstance(validation_result, dict) and validation_result.get("valid") and not validation_result.get("errors"):
        debug_status = "SKIPPED"
    else:
        # ================= DEBUG LOOP =================
        debug_status = run_debugger(
            components=components,
            project_name=project_name,
            validation_result=validation_result,
            context=str(plan),
            steps=steps,
            errors=errors,
            request_id=request_id
        )

    return {
        "project_name": project_name,
        "files": success_files,
        "context": str(plan),
        "debug_status": debug_status,
        "dependencies": build_summary.get("dependencies", {
            "status": "unknown",
            "errors": ["DEPENDENCY_RESULT_MISSING"],
        }),
    }

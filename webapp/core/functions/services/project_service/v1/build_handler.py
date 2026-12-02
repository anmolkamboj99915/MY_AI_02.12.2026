import os
import ntpath

from core.functions.logging.logger.logger import log_error


def run_builder(components, plan, prompt, steps, errors, request_id=None):

    steps.append("builder")

    if not isinstance(plan, dict):
        log_error("Invalid plan provided", request_id=request_id)
        errors.append("INVALID_PLAN")
        return None

    required = ["builder", "generator"]
    for key in required:
        if key not in components:
            log_error(f"Missing component → {key}", request_id=request_id)
            errors.append(f"MISSING_{key.upper()}")
            return None

    raw_folders = plan.get("folders", [])
    if raw_folders is None:
        raw_folders = []

    if not isinstance(raw_folders, list):
        log_error("Plan folders must be a list", request_id=request_id)
        errors.append("PLAN_HAS_INVALID_FOLDERS")
        return None

    folders = []
    seen_folders = set()
    invalid_folders = []
    duplicate_folders = []

    for index, folder_entry in enumerate(raw_folders):
        folder_path = (
            folder_entry.get("name")
            if isinstance(folder_entry, dict)
            else folder_entry
        )

        if not isinstance(folder_path, str) or not folder_path.strip():
            invalid_folders.append(index)
            continue

        folder_path = folder_path.strip()
        normalized_folder = os.path.normpath(folder_path.replace("\\", "/"))
        drive, _ = ntpath.splitdrive(folder_path)

        if (
            os.path.isabs(normalized_folder)
            or ntpath.isabs(folder_path)
            or drive
            or normalized_folder in {".", ".."}
            or normalized_folder.startswith(".." + os.sep)
            or normalized_folder.startswith("../")
        ):
            invalid_folders.append(index)
            continue

        key = normalized_folder.replace("\\", "/").lower()
        if key in seen_folders:
            duplicate_folders.append(folder_path)
            continue

        seen_folders.add(key)
        folders.append(normalized_folder)

    if invalid_folders:
        log_error(
            f"Plan contains invalid folder entries at indexes {invalid_folders}",
            request_id=request_id
        )
        errors.append("PLAN_HAS_INVALID_FOLDERS")
        return None

    if duplicate_folders:
        log_error(
            f"Plan contains duplicate folder paths: {duplicate_folders}",
            request_id=request_id
        )
        errors.append("PLAN_HAS_DUPLICATE_FOLDER_PATHS")
        return None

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

    # Allocate a project directory only after the plan file list is valid.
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

    # Validation, review and repair are owned by project_service.main.

    return {
        "project_name": project_name,
        "files": success_files,
        "context": str(plan),
        "dependencies": build_summary.get("dependencies", {
            "status": "unknown",
            "errors": ["DEPENDENCY_RESULT_MISSING"],
        }),
    }

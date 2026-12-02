import os


def _failed_review(code, warnings):
    warnings.append(code)
    return {
        "status": "failed",
        "issues": [],
        "errors": [code],
    }


def run_reviewer(components, project_name, files, context, prompt, steps, warnings, request_id=None):
    steps.append("reviewer")

    reviewer = components.get("reviewer") if isinstance(components, dict) else None
    if reviewer is None or not callable(getattr(reviewer, "review", None)):
        return _failed_review("MISSING_REVIEWER", warnings)

    if not isinstance(project_name, str) or not project_name.strip():
        return _failed_review("INVALID_PROJECT_PATH", warnings)

    if not isinstance(files, (list, tuple, set)) or not files:
        return _failed_review("NO_REVIEW_FILES", warnings)

    base_path = os.path.realpath(project_name)
    files_data = []
    file_errors = []

    for file_path in files:
        if not isinstance(file_path, str) or not file_path.strip():
            file_errors.append("INVALID_REVIEW_FILE_PATH")
            continue

        full_path = os.path.realpath(os.path.join(base_path, file_path))

        try:
            if os.path.commonpath([base_path, full_path]) != base_path:
                file_errors.append("REVIEW_FILE_OUTSIDE_PROJECT")
                continue
        except ValueError:
            file_errors.append("REVIEW_FILE_OUTSIDE_PROJECT")
            continue

        if not os.path.isfile(full_path):
            file_errors.append("REVIEW_FILE_MISSING")
            continue

        try:
            with open(full_path, "r", encoding="utf-8") as file_handle:
                files_data.append({
                    "path": full_path,
                    "content": file_handle.read(),
                })
        except (OSError, UnicodeError):
            file_errors.append("REVIEW_FILE_READ_FAILED")

    if file_errors:
        return _failed_review("REVIEW_INPUT_INCOMPLETE", warnings)

    if not files_data:
        return _failed_review("NO_REVIEWABLE_FILES", warnings)

    try:
        result = reviewer.review(
            files_data,
            context,
            request_id=request_id,
        )
    except Exception:
        return _failed_review("REVIEWER_EXECUTION_FAILED", warnings)

    if not isinstance(result, dict) or not isinstance(result.get("issues"), list):
        return _failed_review("INVALID_REVIEWER_RESPONSE", warnings)

    issues = result["issues"]
    if any(not isinstance(issue, dict) for issue in issues):
        return _failed_review("INVALID_REVIEW_ISSUE", warnings)

    if issues:
        warnings.append(f"Reviewer issues: {len(issues)}")

    return {
        "status": "success",
        "issues": issues,
        "errors": [],
    }

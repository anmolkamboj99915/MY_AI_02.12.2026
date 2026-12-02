from core.functions.logging.logger.logger import log_info, log_error
from .review_handler import run_reviewer
from core.functions.agents.fixer_agent.utils.file_handler import (
    make_file_loader,
    make_file_writer,
)


def _extract_file_path_from_error(err):
    if not isinstance(err, str):
        return "unknown"

    if "Runtime error in " in err:
        file_path = err.split("Runtime error in ", 1)[1].split("→", 1)[0].strip()
        if ".py" in file_path:
            return file_path.split(".py", 1)[0] + ".py"
        return file_path or "unknown"

    if "Syntax error in " in err:
        file_path = err.split("Syntax error in ", 1)[1].split("→", 1)[0].strip()
        return file_path or "unknown"

    if ".py" in err:
        return err.split(".py", 1)[0] + ".py"

    return "unknown"


def run_validation_and_fix(
    components,
    project_name,
    review_result,
    prompt,
    context,
    steps,
    warnings,
    errors,
    request_id=None,
    job_id=None,
    files=None
):

    if "validator" not in components or "fixer" not in components:
        log_error("Missing validator/fixer component", request_id=request_id, job_id=job_id)
        errors.append("MISSING_COMPONENTS")
        return {"valid": False, "errors": ["Missing components"]}

    validator = components["validator"]
    fixer = components["fixer"]

    review_result = run_reviewer(
        components,
        project_name,
        files,
        context,
        prompt,
        steps,
        warnings,
        request_id
    )

    if not isinstance(review_result, dict) or review_result.get("status") != "success":
        review_errors = (
            review_result.get("errors", [])
            if isinstance(review_result, dict)
            else ["INVALID_REVIEWER_RESPONSE"]
        )
        errors.extend(str(error) for error in review_errors)
        log_error(
            "Reviewer did not complete successfully",
            request_id=request_id,
            job_id=job_id
        )
        return {
            "valid": False,
            "errors": ["REVIEWER_FAILED"],
            "review_errors": review_errors,
        }

    max_attempts = 3
    validation = {"valid": False, "errors": []}

    for attempt in range(max_attempts):

        steps.append("validator")

        log_info(
            f"Validation attempt {attempt+1} → {project_name}",
            request_id=request_id,
            job_id=job_id
        )

        validation = validator.validate(project_name)

        if not isinstance(validation, dict):
            log_error(
                "Validator returned invalid response",
                request_id=request_id,
                job_id=job_id
            )
            errors.append("Invalid validator response")
            return {"valid": False, "errors": ["Invalid validator response"]}

        is_valid = validation.get("valid")
        errors_raw = validation.get("errors")

        if (
            not isinstance(is_valid, bool)
            or not isinstance(errors_raw, list)
            or any(not isinstance(error, str) or not error.strip() for error in errors_raw)
        ):
            log_error(
                "Validator returned an invalid result contract",
                request_id=request_id,
                job_id=job_id
            )
            errors.append("INVALID_VALIDATOR_RESPONSE")
            return {
                "valid": False,
                "errors": ["INVALID_VALIDATOR_RESPONSE"],
            }

        if is_valid and errors_raw:
            log_error(
                "Validator returned valid=true with non-empty errors",
                request_id=request_id,
                job_id=job_id
            )
            errors.append("INCONSISTENT_VALIDATOR_RESPONSE")
            return {
                "valid": False,
                "errors": ["INCONSISTENT_VALIDATOR_RESPONSE"],
            }

        validation_errors = errors_raw

        if not isinstance(review_result, dict) or review_result.get("status") != "success":
            review_errors = (
                review_result.get("errors", [])
                if isinstance(review_result, dict)
                else ["INVALID_REVIEWER_RESPONSE"]
            )
            errors.extend(str(error) for error in review_errors)
            log_error(
                "Reviewer did not complete successfully",
                request_id=request_id,
                job_id=job_id
            )
            return {
                "valid": False,
                "errors": ["REVIEWER_FAILED"],
                "review_errors": review_errors,
            }

        issues = review_result.get("issues")
        if not isinstance(issues, list):
            return {
                "valid": False,
                "errors": ["INVALID_REVIEWER_ISSUES"],
            }

        if is_valid and not validation_errors and not issues:
            log_info(
                "Validation passed successfully",
                request_id=request_id,
                job_id=job_id
            )
            return validation
        
        if not validation_errors and issues:
            issue_message = f"Reviewer reported {len(issues)} unresolved issue(s)"
            log_error(
                issue_message,
                request_id=request_id,
                job_id=job_id
            )
            errors.append(issue_message)
            return {
                "valid": False,
                "errors": [issue_message],
                "review_issues": issues,
            }

        if not validation_errors:
            log_error(
                "Validation failed but no errors provided",
                request_id=request_id,
                job_id=job_id
            )
            errors.append("Validator returned no errors")
            continue

        # ---------------- PREPARE FIX ----------------
        steps.append("fixer")

        failed_files = []
        failure_reasons = {}

        for err in validation_errors:
            try:
                file_path = _extract_file_path_from_error(err)

                if isinstance(err, str):
                    if file_path == "unknown" and "→" in err:
                        file_path = err.split("→")[0].replace("Syntax error in ", "").strip()
                    elif file_path == "unknown" and ".py" in err:
                        file_path = err.split(".py")[0] + ".py"

                if file_path != "unknown":
                    if file_path not in failure_reasons:
                        failed_files.append(file_path)
                    failure_reasons[file_path] = err

            except Exception as parse_error:
                log_error(
                    f"Error parsing validation error → {err}",
                    request_id=request_id,
                    job_id=job_id,
                    exc=parse_error
                )

        if not failed_files:
            log_error(
                "No valid files to fix from validation errors",
                request_id=request_id,
                job_id=job_id
            )
            errors.append("No fixable files detected")
            continue

        log_info(
            f"Fix attempt {attempt+1} for {len(failed_files)} files",
            request_id=request_id,
            job_id=job_id
        )

        # ---------------- FIX EXECUTION ----------------
        try:
            fixer.fix(
                project_name,
                {
                    "diagnoses": [
                        {
                            "file": f,
                            "error": failure_reasons.get(f, "")
                        } for f in failed_files
                    ]
                },
                project_context=context,
                file_loader=make_file_loader(project_name),
                file_writer=make_file_writer(project_name, request_id=request_id),
                request_id=request_id
            )

        except Exception as e:
            log_error(
                "Fixer execution failed",
                request_id=request_id,
                job_id=job_id,
                exc=e
            )
            errors.append(str(e))
        # Refresh the reviewer against the same generated file set after repairs.
        review_result = run_reviewer(
            components,
            project_name,
            files,
            context,
            prompt,
            steps,
            warnings,
            request_id
        )

        if not isinstance(review_result, dict) or review_result.get("status") != "success":
            review_errors = (
                review_result.get("errors", [])
                if isinstance(review_result, dict)
                else ["INVALID_REVIEWER_RESPONSE"]
            )
            errors.extend(str(error) for error in review_errors)
            return {
                "valid": False,
                "errors": ["REVIEWER_FAILED"],
                "review_errors": review_errors,
            }
    # ---------------- FINAL FAILURE ----------------
    log_error(
        "Validation failed after max attempts",
        request_id=request_id,
        job_id=job_id
    )

    if (
        not isinstance(review_result, dict)
        or review_result.get("status") != "success"
        or review_result.get("issues")
    ):
        remaining_issues = (
            review_result.get("issues", [])
            if isinstance(review_result, dict)
            else []
        )
        return {
            "valid": False,
            "errors": ["REVIEWER_ISSUES_REMAINING"],
            "review_issues": remaining_issues,
        }

    return validation

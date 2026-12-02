from core.functions.logging.logger.logger import log_info, log_error


MAX_DEBUG_RETRIES = 3


def _extract_file_path_from_error(err):
    if not isinstance(err, str):
        return "unknown"

    if "Runtime error in " in err:
        file_path = err.split("Runtime error in ", 1)[1].split("â†’", 1)[0].strip()
        if ".py" in file_path:
            return file_path.split(".py", 1)[0] + ".py"
        return file_path or "unknown"

    if "Syntax error in " in err:
        file_path = err.split("Syntax error in ", 1)[1].split("â†’", 1)[0].strip()
        return file_path or "unknown"

    if ".py" in err:
        return err.split(".py", 1)[0] + ".py"

    return "unknown"


def run_debugger(
    components,
    project_name,
    validation_result,
    context,
    steps,
    errors,
    request_id=None,
    job_id=None
):

    steps.append("debugger")

    required = ["debugger", "fixer", "validator"]
    for key in required:
        if key not in components:
            log_error(f"Missing component → {key}", request_id=request_id, job_id=job_id)
            errors.append(f"MISSING_{key.upper()}")
            return "FAILED"

    log_info(
        f"Debugger started → {project_name}",
        request_id=request_id,
        job_id=job_id
    )

    raw_errors = validation_result.get("errors") if isinstance(validation_result, dict) else None

    if raw_errors is None:
        log_info(
            "No errors to debug",
            request_id=request_id,
            job_id=job_id
        )
        return "NO_ERRORS"

    if not isinstance(raw_errors, (list, tuple)):
        raw_errors = [raw_errors]

    # ================= DEBUG LOOP =================
    for attempt in range(1, MAX_DEBUG_RETRIES + 1):

        log_info(
            f"[DEBUG LOOP] Attempt {attempt}",
            request_id=request_id,
            job_id=job_id
        )

        structured_errors = []

        # ================= ERROR STRUCTURING =================
        for err in raw_errors:
            try:
                file_path = _extract_file_path_from_error(err)

                if isinstance(err, str):
                    if file_path == "unknown" and "→" in err:
                        file_path = err.split("→")[0].replace("Syntax error in ", "").strip()
                    elif file_path == "unknown" and ".py" in err:
                        file_path = err.split(".py")[0] + ".py"

                structured_errors.append({
                    "file": file_path,
                    "message": str(err),
                    "type": "runtime"
                })

            except Exception as parse_error:
                log_error(
                    f"Error parsing validation error → {err}",
                    request_id=request_id,
                    job_id=job_id,
                    exc=parse_error
                )

        log_info(
            f"Structured {len(structured_errors)} errors",
            request_id=request_id,
            job_id=job_id
        )

        # ================= DEBUG + FIX =================
        try:
            diagnosis = components["debugger"].debug(
                project_name,
                structured_errors,
                context,
                request_id=request_id
            )

            if not diagnosis or not isinstance(diagnosis, dict) or not diagnosis.get("diagnoses"):
                log_error(
                    "Debugger returned empty diagnosis",
                    request_id=request_id,
                    job_id=job_id
                )
                return "FAILED"

            components["fixer"].fix(
                project_name,
                diagnosis,
                project_context=context,
                request_id=request_id
            )

        except Exception as e:
            log_error(
                "Debugger/Fixer execution failed",
                request_id=request_id,
                job_id=job_id,
                exc=e
            )
            errors.append(str(e))
            return "FAILED"

        # ================= RE-VALIDATION =================
        try:
            new_validation = components["validator"].validate(project_name)

            if not isinstance(new_validation, dict):
                log_error("Invalid validation result", request_id=request_id, job_id=job_id)
                return "FAILED"

            is_valid = new_validation.get("valid")
            new_errors = new_validation.get("errors")

            if not isinstance(is_valid, bool) or not isinstance(new_errors, list):
                log_error(
                    "Debugger re-validation returned an invalid result contract",
                    request_id=request_id,
                    job_id=job_id
                )
                errors.append("INVALID_DEBUG_VALIDATION_RESULT")
                return "FAILED"

            if is_valid and not new_errors:
                log_info(
                    f"[DEBUG LOOP] Resolved on attempt {attempt}",
                    request_id=request_id,
                    job_id=job_id
                )
                return "RESOLVED"

            if not is_valid and not new_errors:
                log_error(
                    "Debugger re-validation failed without diagnostic errors",
                    request_id=request_id,
                    job_id=job_id
                )
                errors.append("DEBUG_VALIDATION_FAILED_WITHOUT_ERRORS")
                return "FAILED"

            if is_valid and new_errors:
                log_error(
                    "Debugger re-validation returned contradictory valid/errors values",
                    request_id=request_id,
                    job_id=job_id
                )
                errors.append("INCONSISTENT_DEBUG_VALIDATION_RESULT")
                return "FAILED"

            raw_errors = new_errors

        except Exception as e:
            log_error(
                "Re-validation failed",
                request_id=request_id,
                job_id=job_id,
                exc=e
            )
            errors.append(str(e))
            return "FAILED"

    # ================= MAX RETRIES FAILED =================
    log_error(
        "Max debug attempts reached",
        request_id=request_id,
        job_id=job_id
    )

    return "FAILED"

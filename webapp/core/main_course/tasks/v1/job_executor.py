from core.main_course.job_manager.job_manager import JobManager
from core.functions.logging.logger import logger


def execute_generation(job_id, prompt, request_id=None):

    # ---------------- VALIDATION ----------------
    if not job_id or not isinstance(job_id, str):
        raise ValueError("Invalid job_id")

    if not prompt or not isinstance(prompt, str):
        raise ValueError("Invalid prompt")

    try:
        logger.info(f"Starting project generation → {job_id}", extra={"request_id": request_id})

        from core.functions.services.project_service import generate_project

        # ---------------- UPDATE PROGRESS ----------------
        JobManager.update_job(
            job_id,
            progress="generating_project",
            request_id=request_id
        )

        # ---------------- RUN GENERATION ----------------
        result = generate_project(
            prompt,
            request_id=request_id,
            job_id=job_id
        )

        if not isinstance(result, dict) or result.get("status") != "success":
            if isinstance(result, dict) and result.get("status") == "failed":
                failure_result = result
                failure_message = result.get("errors") or "Project generation failed"
            else:
                failure_message = (
                    "Invalid generation result: expected a dictionary "
                    "with status='success'"
                )
                failure_result = {
                    "status": "failed",
                    "errors": [failure_message],
                }

            JobManager.fail_job(
                job_id,
                failure_message,
                request_id=request_id
            )
            return failure_result

        # ---------------- MARK COMPLETE ----------------
        JobManager.complete_job(
            job_id,
            result,
            request_id=request_id
        )

        logger.info(f"Project generation completed → {job_id}", extra={"request_id": request_id})

        return result

    except Exception as e:

        logger.error(f"Project generation failed → {job_id} → {e}", extra={"request_id": request_id})

        JobManager.fail_job(
            job_id,
            str(e),
            request_id=request_id
        )

        raise

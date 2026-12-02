from core.functions.logging.logger import logger
from core.main_course.job_manager.job_manager import JobManager

from .job_initializer import ensure_and_start_job
from .job_executor import execute_generation


def run_generation_job(job_id, prompt, request_id=None):

    # ---------------- VALIDATION ----------------
    if not job_id or not isinstance(job_id, str):
        raise ValueError("Invalid job_id")

    if not prompt or not isinstance(prompt, str):
        raise ValueError("Invalid prompt")

    extra = {"request_id": request_id} if request_id else None

    # ---------------- INIT ----------------
    try:
        ensure_and_start_job(job_id, request_id)
    except Exception as e:
        logger.error(
            f"Job initialization failed → {job_id} → {e}",
            extra=extra
        )
        JobManager.fail_job(job_id, str(e), request_id=request_id)
        raise

    logger.info(
        f"Job execution started → {job_id}",
        extra=extra
    )

    try:

        # ---------------- EXECUTION ----------------
        generation_result = execute_generation(job_id, prompt, request_id)

        if isinstance(generation_result, dict) and generation_result.get("status") == "failed":
            logger.error(
                f"Job execution returned failure → {job_id}",
                extra=extra
            )
        else:
            logger.info(
                f"Job execution completed → {job_id}",
                extra=extra
            )

        return generation_result

    except Exception as e:

        logger.error(
            f"Job execution failed → {job_id} → {e}",
            extra=extra
        )

        raise
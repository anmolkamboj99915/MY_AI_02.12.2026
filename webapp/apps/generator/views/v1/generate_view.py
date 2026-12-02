from django.http import JsonResponse
from core.functions.logging.logger import logger
from core.main_course.job_manager import JobManager
from core.main_course.tasks import run_generation_job
import uuid
import threading

from .utils import (
    validate_post_request,
    validate_json_request,
    parse_json_body,
    validate_prompt
)


def generate(request):
    """Accept a prompt and start project generation in a background thread."""

    # ---------------- METHOD CHECK ----------------
    request_id = str(uuid.uuid4())

    error = validate_post_request(request, request_id)
    if error:
        return error

    try:
        # ---------------- CONTENT TYPE CHECK ----------------
        error = validate_json_request(request, request_id)
        if error:
            return error

        # ---------------- SAFE JSON LOAD ----------------
        body, error = parse_json_body(request, request_id)
        if error:
            return error

        prompt, error = validate_prompt(body, request_id)
        if error:
            return error

        logger.info(
            "API request received",
            extra={
                "request_id": request_id,
                "prompt_length": len(prompt),
            }
        )

        # ---------------- CREATE JOB ----------------
        job_id = str(uuid.uuid4())
        JobManager.create_job(job_id, request_id=request_id)

        # ---------------- RUN IN BACKGROUND ----------------
        try:
            worker = threading.Thread(
                target=run_generation_job,
                args=(job_id, prompt, request_id),
                daemon=True
            )
            worker.start()
        except Exception as dispatch_error:
            JobManager.fail_job(
                job_id,
                f"Background worker dispatch failed: {dispatch_error}",
                request_id=request_id
            )
            raise

        logger.info(
            f"Job dispatched → {job_id}",
            extra={"request_id": request_id}
        )

        # ---------------- RETURN IMMEDIATELY ----------------
        return JsonResponse({
            "status": "accepted",
            "request_id": request_id,
            "job_id": job_id,
            "message": "Project generation started"
        })

    except Exception as e:
        logger.exception(
            f"Generate API failed → {e}",
            extra={"request_id": request_id}
        )

        return JsonResponse({
            "status": "error",
            "request_id": request_id,
            "message": str(e)
        }, status=500)

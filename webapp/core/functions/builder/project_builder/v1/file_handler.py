import os
import ntpath
import tempfile

from core.functions.logging.logger import log_info, log_error, log_warning


def prepare_file_path(file_path, request_id=None, job_id=None):

    if isinstance(file_path, dict):
        file_path = file_path.get("path") or file_path.get("name")

    if not isinstance(file_path, str) or not file_path.strip():
        log_warning(
            "Skipped empty or invalid file entry",
            request_id=request_id,
            job_id=job_id
        )
        return None, True

    file_path = file_path.strip()
    normalized_input = file_path.replace("\\", "/")
    drive, _ = ntpath.splitdrive(file_path)
    path_parts = normalized_input.split("/")

    if (
        os.path.isabs(normalized_input)
        or ntpath.isabs(file_path)
        or drive
        or any(part == ".." for part in path_parts)
    ):
        log_warning(
            f"Skipped unsafe or absolute file path: {file_path}",
            request_id=request_id,
            job_id=job_id
        )
        return None, True

    file_path = os.path.normpath(normalized_input)
    basename = os.path.basename(file_path)

    if basename in {"", ".", ".."} or (
        "." not in basename and basename.lower() not in ["dockerfile", "makefile"]
    ):
        log_warning(
            f"Skipped invalid file path: {file_path}",
            request_id=request_id,
            job_id=job_id
        )
        return None, True

    return file_path, False


def write_file(full_path, code, file_path, request_id=None, job_id=None):

    # ================= VALIDATION =================
    if not isinstance(full_path, str) or not full_path.strip():
        log_error(
            f"Invalid full_path → {full_path}",
            request_id=request_id,
            job_id=job_id
        )
        return False

    if not isinstance(file_path, str):
        file_path = str(file_path or "")

    if not code or not isinstance(code, str) or not code.strip():
        log_error(
            f"Invalid code, not writing file → {file_path}",
            request_id=request_id,
            job_id=job_id
        )
        return False

    temp_path = None

    try:
        # ================= ENSURE DIRECTORY =================
        dir_name = os.path.dirname(full_path)
        if dir_name:
            os.makedirs(dir_name, exist_ok=True)

        # ================= ATOMIC WRITE =================
        with tempfile.NamedTemporaryFile(
            "w",
            delete=False,
            dir=dir_name or ".",
            encoding="utf-8"
        ) as tmp_file:
            tmp_file.write(code)
            temp_path = tmp_file.name

        os.replace(temp_path, full_path)

        log_info(
            f"File written: {full_path}",
            request_id=request_id,
            job_id=job_id
        )

        return True

    except Exception as e:
        log_error(
            f"Failed to write file [{full_path}]",
            request_id=request_id,
            job_id=job_id,
            exc=e
        )
        return False

    finally:
        # ================= CLEANUP TEMP FILE =================
        if temp_path and os.path.exists(temp_path) and temp_path != full_path:
            try:
                os.remove(temp_path)
            except Exception as e:
                log_warning(
                    f"Temp cleanup failed → {e}",
                    request_id=request_id,
                    job_id=job_id
                )
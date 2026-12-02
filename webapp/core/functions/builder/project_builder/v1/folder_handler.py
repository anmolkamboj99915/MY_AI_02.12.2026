import os
from core.functions.logging.logger import log_info, log_error, log_warning


def create_project_root(project_name, request_id=None):

    if not isinstance(project_name, str) or not project_name.strip():
        log_error("Invalid project_name", request_id=request_id)
        raise ValueError("Invalid project_name")

    if ".." in project_name:
        log_error("Unsafe project_name detected", request_id=request_id)
        raise ValueError("Unsafe project_name")

    project_name = os.path.normpath(project_name)

    try:
        os.makedirs(project_name, exist_ok=True)

        log_info(
            f"Project directory created: {project_name}",
            request_id=request_id
        )

    except Exception as e:
        log_error(
            f"Failed to create project directory → {e}",
            request_id=request_id
        )
        raise


def create_folders(project_name, folders, request_id=None):

    if not isinstance(folders, list):
        raise TypeError("folders must be a list")

    abs_root = os.path.abspath(project_name)

    for folder in folders:

        if isinstance(folder, dict):
            folder = folder.get("name")

        if not isinstance(folder, str) or not folder.strip():
            log_error(
                "Invalid folder entry",
                request_id=request_id
            )
            raise ValueError("Invalid folder entry")

        full_path = os.path.normpath(os.path.join(project_name, folder))
        abs_path = os.path.abspath(full_path)

        try:
            if os.path.commonpath([abs_root, abs_path]) != abs_root:
                log_error(
                    f"Blocked unsafe folder path: {folder}",
                    request_id=request_id
                )
                raise ValueError(f"Unsafe folder path: {folder}")

            os.makedirs(full_path, exist_ok=True)

            log_info(
                f"Folder created: {full_path}",
                request_id=request_id
            )

        except Exception as e:
            log_error(
                f"Failed to create folder [{folder}] → {e}",
                request_id=request_id
            )
            raise
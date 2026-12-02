import os

from core.functions.logging.logger import log_info, log_error

from .folder_handler import create_project_root, create_folders
from .file_handler import prepare_file_path, write_file
from .code_generator import generate_code_for_file
from .summary import build_summary


def create_parent_dir(full_path, file_path, request_id=None, job_id=None):

    dir_name = os.path.dirname(full_path)

    if dir_name:
        try:
            os.makedirs(dir_name, exist_ok=True)
        except Exception as e:
            log_error(
                f"Failed to create directory [{dir_name}]",
                request_id=request_id,
                job_id=job_id,
                exc=e
            )
            return str(e)

    return None


class ProjectBuilder:

    def build(self, project_name, folders, files, generator, prompt, project_context="", request_id=None, job_id=None):

        if not isinstance(project_name, str) or not project_name.strip():
            log_error("Invalid project_name", request_id=request_id, job_id=job_id)
            return build_summary([], [], {"project": "Invalid project_name"}, request_id)

        if not isinstance(files, list):
            files = []

        if not generator:
            log_error("Invalid generator provided", request_id=request_id, job_id=job_id)
            return build_summary([], files, {"generator": "Invalid generator"}, request_id)

        if not isinstance(prompt, str):
            prompt = str(prompt or "")

        log_info(
            f"Build started → {project_name}",
            request_id=request_id,
            job_id=job_id
        )

        create_project_root(project_name, request_id)

        create_folders(project_name, folders, request_id)

        success_files = []
        failed_files = []
        failure_reasons = {}

        for file_index, file_obj in enumerate(files):

            if isinstance(file_obj, dict):
                file_path = file_obj.get("path")
            else:
                file_path = file_obj

            if not isinstance(file_path, str) or not file_path.strip():
                failure_key = f"<entry:{file_index}>"
                failed_files.append(failure_key)
                failure_reasons[failure_key] = "Invalid file path entry"
                continue

            original_file_path = file_path
            file_path, skip = prepare_file_path(file_path, request_id, job_id)
            if skip:
                failed_files.append(original_file_path)
                failure_reasons[original_file_path] = "File path rejected by builder"
                continue

            full_path = os.path.normpath(os.path.join(project_name, file_path))

            abs_root = os.path.abspath(project_name)
            abs_path = os.path.abspath(full_path)

            if not os.path.commonpath([abs_root, abs_path]) == abs_root:
                log_error(
                    f"Blocked unsafe file path → {file_path}",
                    request_id=request_id,
                    job_id=job_id
                )
                failed_files.append(file_path)
                failure_reasons[file_path] = "Unsafe path"
                continue

            dir_error = create_parent_dir(full_path, file_path, request_id, job_id)
            if dir_error:
                failed_files.append(file_path)
                failure_reasons[file_path] = dir_error
                continue

            try:
                code = generate_code_for_file(
                    generator,
                    file_path,
                    prompt,
                    project_context,
                    project_name,
                    request_id
                )
            except Exception as e:
                log_error(
                    f"Code generation failed → {file_path}",
                    request_id=request_id,
                    job_id=job_id,
                    exc=e
                )
                failed_files.append(file_path)
                failure_reasons[file_path] = "Generation failed"
                continue

            if not code or not isinstance(code, str) or not code.strip():
                log_error(
                    f"Empty code generated → {file_path}",
                    request_id=request_id,
                    job_id=job_id
                )
                failed_files.append(file_path)
                failure_reasons[file_path] = "Empty code generated"
                continue

            write_success = write_file(full_path, code, file_path, request_id, job_id)

            if not write_success:
                log_error(
                    f"Write failed → {file_path}",
                    request_id=request_id,
                    job_id=job_id
                )
                failed_files.append(file_path)
                failure_reasons[file_path] = "Write failed"
                continue

            log_info(
                f"File success → {file_path}",
                request_id=request_id,
                job_id=job_id
            )

            success_files.append(file_path)

        log_info(
            f"Build completed → {project_name}",
            request_id=request_id,
            job_id=job_id
        )

        # ---------------- DEPENDENCY GENERATION ----------------
        dependency_result = {
            "status": "failed",
            "errors": ["DEPENDENCY_MANAGER_UNAVAILABLE"],
            "path": None,
            "dependencies": [],
            "added": [],
        }

        try:
            from core.functions.dependency.dependency_manager.dependency_manager import DependencyManager

            dep_manager = DependencyManager()
            dependency_result = dep_manager.process(project_name)

            if (
                not isinstance(dependency_result, dict)
                or dependency_result.get("status") != "success"
            ):
                log_error(
                    "Dependency manifest generation did not complete successfully",
                    request_id=request_id,
                    job_id=job_id
                )
            else:
                log_info(
                    f"Dependency manifest processing completed → {project_name}",
                    request_id=request_id,
                    job_id=job_id
                )

        except Exception as e:
            log_error(
                f"Dependency generation failed → {e}",
                request_id=request_id,
                job_id=job_id,
                exc=e
            )
            dependency_result = {
                "status": "failed",
                "errors": ["DEPENDENCY_GENERATION_EXCEPTION"],
                "path": None,
                "dependencies": [],
                "added": [],
            }
        
        # 🔥 ADD THIS BLOCK (Builder → Memory feedback)
        try:
            from core.functions.memory.project_memory.project_memory import ProjectMemory

            if isinstance(project_name, str) and project_name.strip():
                memory = ProjectMemory(project_name)

                memory.add_build_result({
                    "success": success_files,
                    "failed": failed_files,
                    "failure_reasons": failure_reasons
                })

        except Exception as e:
            log_error(f"Builder → memory store failed → {e}")

        result = build_summary(success_files, failed_files, failure_reasons, request_id)
        result["dependencies"] = dependency_result
        return result
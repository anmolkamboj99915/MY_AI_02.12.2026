import os
import re

from core.functions.logging.logger import logger


class DependencyManager:

    def __init__(self):
        self.dependencies = set()

    @staticmethod
    def _requirement_key(requirement_line):
        """Return a normalized distribution name from a requirements line."""
        line = requirement_line.strip()
        if not line or line.startswith(("#", "-")):
            return None

        match = re.match(r"([A-Za-z0-9_.-]+)", line)
        if not match:
            return None

        return re.sub(r"[-_.]+", "-", match.group(1)).lower()

    # ---------------- EXTRACT IMPORTS ----------------
    def extract_from_code(self, code):
        try:
            if not code or not isinstance(code, str):
                return

            # import x, y
            import_matches = re.findall(
                r'^\s*import\s+([a-zA-Z0-9_,\s\.]+)',
                code,
                re.MULTILINE
            )

            for match in import_matches:
                parts = match.split(",")
                for part in parts:
                    base = part.strip().split(".")[0]
                    if base:
                        self.dependencies.add(base)

            # from x import y
            from_matches = re.findall(
                r'^\s*from\s+([a-zA-Z_][a-zA-Z0-9_\.]*)\s+import',
                code,
                re.MULTILINE
            )

            for imp in from_matches:
                base = imp.split(".")[0]
                if base:
                    self.dependencies.add(base)

        except Exception as e:
            logger.error(f"[Dependency] Extraction failed → {e}")

    # ---------------- SCAN PROJECT ----------------
    def scan_project(self, project_path):
        if not project_path or not os.path.exists(project_path):
            logger.error(f"[Dependency] Invalid project path → {project_path}")
            return

        for root, _, files in os.walk(project_path):
            for file in files:
                if file.endswith(".py"):
                    path = os.path.join(root, file)

                    try:
                        with open(path, "r", encoding="utf-8") as file_handle:
                            self.extract_from_code(file_handle.read())

                    except Exception as e:
                        logger.error(f"[Dependency] File read failed → {path} → {e}")

    # ---------------- FILTER BUILTINS ----------------
    def filter_dependencies(self):
        builtin_ignore = {
            "os", "sys", "re", "json", "time", "math", "random",
            "datetime", "typing", "subprocess", "pathlib",
            "logging", "collections", "itertools", "functools",
            "threading", "uuid"
        }

        self.dependencies = {
            dep for dep in self.dependencies
            if dep not in builtin_ignore
        }

    # ---------------- GENERATE REQUIREMENTS ----------------
    def generate_requirements(self, project_path):
        if not project_path or not os.path.exists(project_path):
            logger.error(f"[Dependency] Invalid path for requirements → {project_path}")
            return {
                "status": "failed",
                "errors": ["INVALID_PROJECT_PATH"],
                "path": None,
                "dependencies": [],
                "added": [],
            }

        req_path = os.path.join(project_path, "requirements.txt")

        try:
            self.filter_dependencies()

            existing_lines = []
            if os.path.isfile(req_path):
                with open(req_path, "r", encoding="utf-8") as file_handle:
                    existing_lines = [
                        line.rstrip("\r\n")
                        for line in file_handle.readlines()
                    ]

            existing_names = {
                key
                for key in (
                    self._requirement_key(line)
                    for line in existing_lines
                )
                if key
            }

            added = []
            for dependency in sorted(self.dependencies):
                key = self._requirement_key(dependency)
                if key and key not in existing_names:
                    added.append(dependency)
                    existing_names.add(key)

            if not existing_lines and not added:
                logger.info("[Dependency] No external dependencies found")
                return {
                    "status": "success",
                    "path": None,
                    "dependencies": [],
                    "added": [],
                    "preserved": 0,
                }

            combined_lines = existing_lines + added
            with open(req_path, "w", encoding="utf-8") as file_handle:
                content = "\n".join(combined_lines).rstrip()
                if content:
                    file_handle.write(content + "\n")

            logger.info(
                f"[Dependency] requirements.txt merged → {req_path}"
            )
            return {
                "status": "success",
                "path": req_path,
                "dependencies": sorted(self.dependencies),
                "added": added,
                "preserved": len(existing_lines),
            }

        except Exception as e:
            logger.error(f"[Dependency] requirements generation failed → {e}")
            return {
                "status": "failed",
                "errors": ["REQUIREMENTS_GENERATION_FAILED"],
                "path": req_path,
                "dependencies": sorted(self.dependencies),
                "added": [],
            }

    # ---------------- MAIN ENTRY ----------------
    def process(self, project_path):
        if not project_path or not isinstance(project_path, str):
            logger.error(f"[Dependency] Invalid project_path → {project_path}")
            return {
                "status": "failed",
                "errors": ["INVALID_PROJECT_PATH"],
                "path": None,
                "dependencies": [],
                "added": [],
            }

        if not os.path.exists(project_path):
            logger.error(f"[Dependency] Invalid project_path → {project_path}")
            return {
                "status": "failed",
                "errors": ["INVALID_PROJECT_PATH"],
                "path": None,
                "dependencies": [],
                "added": [],
            }

        self.dependencies = set()
        self.scan_project(project_path)
        return self.generate_requirements(project_path)

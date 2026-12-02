import ast
import os
import re
import sys

from core.functions.logging.logger import logger


class DependencyManager:

    EXCLUDED_DIRECTORIES = {
        ".git", ".venv", "venv", "env", "node_modules", "__pycache__",
        ".mypy_cache", ".pytest_cache", ".tox",
    }

    MODULE_TO_DISTRIBUTION = {
        "pil": "Pillow",
        "cv2": "opencv-python",
        "sklearn": "scikit-learn",
        "yaml": "PyYAML",
        "bs4": "beautifulsoup4",
        "dotenv": "python-dotenv",
        "jwt": "PyJWT",
        "crypto": "pycryptodome",
        "dateutil": "python-dateutil",
        "mysqldb": "mysqlclient",
        "psycopg2": "psycopg2-binary",
    }

    def __init__(self):
        self.dependencies = set()
        self.local_modules = set()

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
        if not isinstance(code, str) or not code.strip():
            return

        try:
            syntax_tree = ast.parse(code)
        except SyntaxError as error:
            logger.warning(
                f"[Dependency] Import scan skipped invalid Python source → {error}"
            )
            return

        for node in ast.walk(syntax_tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    module_name = alias.name.split(".", 1)[0]
                    if module_name:
                        self.dependencies.add(module_name)

            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                module_name = node.module.split(".", 1)[0]
                if module_name:
                    self.dependencies.add(module_name)

    # ---------------- SCAN PROJECT ----------------
    def scan_project(self, project_path):
        if not project_path or not os.path.isdir(project_path):
            logger.error(f"[Dependency] Invalid project path → {project_path}")
            return

        root_path = os.path.abspath(project_path)
        self.local_modules = set()

        try:
            for entry in os.listdir(root_path):
                entry_path = os.path.join(root_path, entry)

                if os.path.isfile(entry_path) and entry.endswith(".py"):
                    self.local_modules.add(os.path.splitext(entry)[0].lower())
                elif os.path.isdir(entry_path) and entry.lower() not in self.EXCLUDED_DIRECTORIES:
                    contains_python = False
                    for _, subdirs, files in os.walk(entry_path):
                        subdirs[:] = [
                            name for name in subdirs
                            if name.lower() not in self.EXCLUDED_DIRECTORIES
                        ]
                        if any(name.endswith(".py") for name in files):
                            contains_python = True
                            break
                    if contains_python:
                        self.local_modules.add(entry.lower())

        except OSError as error:
            logger.error(f"[Dependency] Local module discovery failed → {error}")

        for root, directories, files in os.walk(root_path):
            directories[:] = [
                name for name in directories
                if name.lower() not in self.EXCLUDED_DIRECTORIES
            ]

            for filename in files:
                if filename.endswith(".py"):
                    file_path = os.path.join(root, filename)
                    try:
                        with open(file_path, "r", encoding="utf-8") as file_handle:
                            self.extract_from_code(file_handle.read())
                    except (OSError, UnicodeError) as error:
                        logger.error(
                            f"[Dependency] File read failed → {file_path} → {error}"
                        )

    # ---------------- FILTER BUILTINS + LOCAL MODULES ----------------
    def filter_dependencies(self):
        standard_library = {
            name.lower()
            for name in getattr(sys, "stdlib_module_names", set())
        }

        normalized_local_modules = {
            name.lower() for name in self.local_modules
        }

        discovered = set()
        for module_name in self.dependencies:
            normalized_name = module_name.lower()

            if (
                normalized_name in standard_library
                or normalized_name in normalized_local_modules
            ):
                continue

            distribution = self.MODULE_TO_DISTRIBUTION.get(
                normalized_name,
                module_name,
            )
            discovered.add(distribution)

        self.dependencies = discovered

    # ---------------- GENERATE REQUIREMENTS ----------------
    def generate_requirements(self, project_path):
        if not project_path or not os.path.isdir(project_path):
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

        except Exception as error:
            logger.error(f"[Dependency] requirements generation failed → {error}")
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

        if not os.path.isdir(project_path):
            logger.error(f"[Dependency] Invalid project_path → {project_path}")
            return {
                "status": "failed",
                "errors": ["INVALID_PROJECT_PATH"],
                "path": None,
                "dependencies": [],
                "added": [],
            }

        self.dependencies = set()
        self.local_modules = set()
        self.scan_project(project_path)
        return self.generate_requirements(project_path)

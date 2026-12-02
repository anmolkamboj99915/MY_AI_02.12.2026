from core.functions.logging.logger import log_info

from .prompt_builder import build_prompt
from .executor import call_llm
from .parser import parse_response


class ReviewerAgent:

    def __init__(self, llm):
        self.llm = llm

    def review(self, files, project_context="", request_id=None):

        if not isinstance(files, list):
            files = []

        log_info(
            f"Reviewer started → {len(files)} files",
            request_id=request_id
        )

        issues = []

        for file in files:

            if not isinstance(file, dict):
                continue

            file_path = file.get("path")
            content = file.get("content", "")

            if not isinstance(file_path, str) or not file_path.strip():
                continue

            if not isinstance(content, str) or not content.strip():
                continue

            # ---------------- PROMPT ----------------
            prompt = build_prompt(file_path, content)

            # ---------------- LLM ----------------
            response = call_llm(self.llm, prompt, file_path, request_id)
            if not response:
                raise RuntimeError(f"Reviewer returned an empty LLM response for {file_path}")

            # ---------------- PARSE ----------------
            parsed_issues = parse_response(response, file_path, request_id)
            if not isinstance(parsed_issues, list):
                raise RuntimeError(f"Reviewer returned an invalid issue list for {file_path}")

            issues.extend(parsed_issues)

        log_info(
            f"Reviewer complete → {len(issues)} issues found",
            request_id=request_id
        )

        return {
            "issues": issues
        }
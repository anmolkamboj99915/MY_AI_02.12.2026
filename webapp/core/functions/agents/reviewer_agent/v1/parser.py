import json
import re

from core.functions.logging.logger import log_error


def _extract_json_payload(response_text):
    """Extract one JSON object, including nested objects, from model output."""
    candidate = response_text.strip()

    if candidate.startswith("```"):
        first_line_end = candidate.find("\n")
        last_fence = candidate.rfind("```")
        if first_line_end < 0 or last_fence <= first_line_end:
            raise ValueError("Incomplete reviewer JSON code fence")
        candidate = candidate[first_line_end + 1:last_fence].strip()

    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError:
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("Reviewer response does not contain a JSON object")
        parsed = json.loads(candidate[start:end + 1])

    if not isinstance(parsed, dict):
        raise ValueError("Reviewer response must be a JSON object")

    return parsed


def parse_response(response, file_path, request_id=None):
    if not isinstance(response, str) or not response.strip():
        raise ValueError(f"Reviewer returned an empty response for {file_path}")

    try:
        parsed = _extract_json_payload(response)
        if "issues" not in parsed or not isinstance(parsed["issues"], list):
            raise ValueError("Reviewer JSON must contain an issues list")

        issues = []
        for issue in parsed["issues"]:
            if not isinstance(issue, dict):
                raise ValueError("Reviewer issue entries must be objects")

            problem = issue.get("problem")
            if not isinstance(problem, str) or not problem.strip():
                raise ValueError("Reviewer issue entries require a non-empty problem")

            severity = str(issue.get("severity", "low")).lower()
            if severity not in {"low", "medium", "high"}:
                severity = "low"

            issues.append({
                "file": file_path,
                "problem": problem,
                "severity": severity,
            })

        return issues

    except Exception as error:
        log_error(
            f"Reviewer parsing failed [{file_path}]",
            request_id=request_id,
            exc=error,
        )
        raise

import json
from django.http import JsonResponse


def validate_post_request(request, request_id):
    """Return an error response unless the request uses POST."""
    if request.method != "POST":
        response = JsonResponse({
            "status": "error",
            "request_id": request_id,
            "message": "Only POST allowed"
        }, status=405)
        response["Allow"] = "POST"
        return response
    return None


def validate_json_request(request, request_id):
    """Return an error response unless the request declares JSON content."""
    content_type = (
        request.content_type or request.META.get("CONTENT_TYPE", "")
    ).strip().lower()
    if content_type != "application/json":
        return JsonResponse({
            "status": "error",
            "request_id": request_id,
            "message": "Content-Type must be application/json"
        }, status=400)
    return None


def parse_json_body(request, request_id):
    """Parse a non-empty UTF-8 JSON request body into a value and error pair."""
    try:
        if not request.body:
            raise ValueError("Empty body")
        return json.loads(request.body.decode("utf-8")), None
    except Exception:
        return None, JsonResponse({
            "status": "error",
            "request_id": request_id,
            "message": "Invalid JSON body"
        }, status=400)


def validate_prompt(body, request_id):
    """Extract a non-empty string prompt from a decoded JSON object."""
    if not isinstance(body, dict):
        return None, JsonResponse({
            "status": "error",
            "request_id": request_id,
            "message": "JSON body must be an object"
        }, status=400)

    prompt = body.get("prompt")
    if prompt is None or (isinstance(prompt, str) and not prompt.strip()):
        return None, JsonResponse({
            "status": "error",
            "request_id": request_id,
            "message": "Prompt is required"
        }, status=400)

    if not isinstance(prompt, str):
        return None, JsonResponse({
            "status": "error",
            "request_id": request_id,
            "message": "Prompt must be a string"
        }, status=400)

    return prompt, None


def method_not_allowed(request_id):
    """Build the standard response for a request using an unsupported method."""
    response = JsonResponse({
        "status": "error",
        "request_id": request_id,
        "message": "Only GET allowed"
    }, status=405)
    response["Allow"] = "GET"
    return response
import requests
import time

from core.functions.logging.logger import log_error, log_info
from .utils import OPENROUTER_API_KEY, MISTRAL_API_KEY, MODEL_NAME


# ================= PROVIDER CALL =================
def call_provider(client, provider, prompt, request_id=None, job_id=None):

    try:

        if provider == "openai":


            if not client:
                raise ValueError("OpenAI client missing")

            r = client.responses.create(
                model=MODEL_NAME,
                input=prompt
            )

            try:
                return r.output[0].content[0].text
            except Exception:
                raise ValueError(f"Invalid OpenAI response → {r}")

        elif provider == "openrouter":

            if not OPENROUTER_API_KEY:
                raise ValueError("OPENROUTER_API_KEY missing")

            r = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "deepseek/deepseek-chat",
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=60
            )

            if r.status_code != 200:
                raise Exception(f"OpenRouter API error: {r.status_code} | {r.text}")

            data = r.json()
            content = data.get("choices", [{}])[0].get("message", {}).get("content")

            if not content:
                raise ValueError("Empty response from openrouter")

            return content

        elif provider == "mistral":

            if not MISTRAL_API_KEY:
                raise ValueError("MISTRAL_API_KEY missing")

            r = requests.post(
                "https://api.mistral.ai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {MISTRAL_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "mistral-small",
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=60
            )

            if r.status_code != 200:
                raise Exception(f"Mistral API error: {r.status_code} | {r.text}")

            data = r.json()
            content = data.get("choices", [{}])[0].get("message", {}).get("content")

            if not content:
                raise ValueError("Empty response from mistral")

            return content

        else:
            raise ValueError(f"Unknown provider: {provider}")

    except Exception as e:
        log_error(
            f"LLM call failed [{provider}]",
            request_id=request_id,
            job_id=job_id,
            exc=e
        )
        raise


# ================= RETRY + FALLBACK =================
def call_with_retry(client, provider, prompt, request_id=None, job_id=None):

    configured_providers = getattr(client, "providers", None)
    if not isinstance(configured_providers, (list, tuple)) or not configured_providers:
        raise ValueError("No configured LLM providers available for retry")

    available_providers = [
        name for name in configured_providers
        if isinstance(name, str) and name.strip()
    ]
    if provider not in available_providers:
        raise ValueError(f"Current provider is not configured: {provider}")

    providers_priority = [provider] + [
        name for name in available_providers if name != provider
    ]

    max_retries = 2
    last_error = None

    for p in providers_priority:

        for attempt in range(max_retries):

            try:
                log_info(
                    f"LLM attempt {attempt+1} using {p}",
                    request_id=request_id,
                    job_id=job_id
                )

                return call_provider(client, p, prompt, request_id, job_id)

            except Exception as e:

                last_error = e

                # stop retry on fatal config errors
                if isinstance(e, ValueError):
                    raise

                log_error(
                    f"Retry failed [{p}] attempt {attempt+1}",
                    request_id=request_id,
                    job_id=job_id,
                    exc=e
                )

                time.sleep(1)

    raise RuntimeError(
        f"All LLM providers failed after retries. Last error: {str(last_error)}"
    )
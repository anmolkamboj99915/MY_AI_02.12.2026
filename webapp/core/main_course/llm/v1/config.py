from dotenv import load_dotenv
import os
from pathlib import Path

# ---------------- PATH RESOLUTION ----------------
BASE_DIR = Path(__file__).resolve().parents[4]  # → webapp/
ENV_PATH = BASE_DIR / ".env"

# Deployment environment variables take precedence over local .env values.
# A missing .env is valid when provider keys are supplied by the environment.
load_dotenv(dotenv_path=ENV_PATH, override=False)

# ---------------- LOAD KEYS ----------------
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY")
MODEL_NAME = os.getenv("MODEL_NAME", "gpt-4o-mini").strip()
